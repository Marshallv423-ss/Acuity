"""Repeatable layered rendering sequences with reference motion and event masks."""
from dataclasses import dataclass

import torch
import torch.nn.functional as F

from common import DEV, gauss_blur, q8, resize
from restoration_data import load_sources, offset, source_paths


@dataclass
class Sequence:
    frames: list
    truth: list
    warp_previous: list
    valid: list
    events: list
    changes: list
    fps: int


SCENARIOS = ("jitter", "render_noise", "pan_slow", "pan_fast", "foliage",
             "thin_geometry", "specular_shadow", "disocclusion", "cut", "exposure", "settings")


def radical_inverse(index, base):
    value, digit = 0.0, 1.0 / base
    while index:
        value += (index % base) * digit
        index //= base
        digit /= base
    return value


def base_grid(size, device):
    uv = (torch.arange(size, device=device, dtype=torch.float32) + 0.5) / size * 2 - 1
    y, x = torch.meshgrid(uv, uv, indexing="ij")
    return torch.stack((x, y), dim=-1)[None]


def make_sequence(scenario, split="val", fps=60, count=3, size=192, duration=0.40, device=DEV):
    if scenario not in SCENARIOS or fps <= 0:
        raise ValueError((scenario, fps))
    ss = 3
    scene_ids = source_paths(split, count)
    photos = load_sources(scene_ids, size, device)
    background = resize(photos, size * ss, size * ss)
    grid = base_grid(size, device)
    yy, xx = base_grid(size * ss, device).unbind(-1)
    # The period is measured in output pixels, so antialiasing differs with phase.
    angle = xx * 79 + yy * (16 + 13 * yy)
    grass = torch.cos(angle * torch.pi).clamp(0, 1).pow(7)
    fence = torch.cos((xx * 62 - yy * 27) * torch.pi).clamp(0, 1).pow(13)
    grain = (0.48 + 0.19 * torch.sin((yy * 18 + xx * 47) * torch.pi))[:, None]
    tint = photos.new_tensor((0.7, 0.95, 0.58)).view(1, 3, 1, 1)
    foliage = tint * (0.2 + 0.62 * grain)
    metal = resize(photos.flip((2,)), size * ss, size * ss) * 0.55 + grain * 0.26
    layers = {
        "foliage": (foliage.expand_as(background), ((yy > 0.0) * (grass > 0.21))[:, None]),
        "thin_geometry": (metal, ((xx + yy * 0.12).abs().lt(0.72) * (fence > 0.24))[:, None]),
        "disocclusion": (metal, ((xx.abs() < 0.31) * (yy.abs() < 0.57))[:, None]),
    }
    velocities = {"pan_slow": (18, 7), "pan_fast": (95, 43), "foliage": (13, 4),
                  "thin_geometry": (19, 1), "specular_shadow": (22, 10), "disocclusion": (21, 9)}
    camera = velocities.get(scenario, (0, 0))
    gen = torch.Generator(device="cpu").manual_seed(18571 + SCENARIOS.index(scenario))
    count_frames = max(4, round(duration * fps))
    sequence = Sequence([], [], [], [], [], [], fps)
    previous = torch.zeros_like(photos[:, :1], dtype=torch.bool)
    previous_cam = previous_object = (0.0, 0.0)
    for frame in range(count_frames):
        time = frame / fps
        crossing = frame == count_frames // 2
        second_half = frame >= count_frames // 2
        cx, cy = camera[0] * time, camera[1] * time
        ox, oy = cx, cy
        texture = background.roll(1, dims=0).flip((-1,)) if scenario == "cut" and second_half else background
        scene = offset(texture, ss * cx, ss * cy, "bicubic")
        visible = torch.zeros_like(previous, dtype=torch.float32)
        if scenario in layers:
            if scenario == "foliage":
                ox += 3.2 * torch.sin(torch.tensor(13 * time)).item()
                oy += 1.7 * torch.sin(torch.tensor(8 * time)).item()
            elif scenario == "disocclusion":
                ox -= 103 * time
                oy -= 1.5 * time
            fg, alpha = layers[scenario]
            a = offset(alpha.float(), ox * ss, oy * ss)
            scene = torch.lerp(scene, offset(fg, ox * ss, oy * ss, "bicubic"), a)
            visible = F.avg_pool2d(a, ss).expand_as(visible)
        if scenario == "specular_shadow":
            spec = (torch.cos((xx * 103 + yy * 88 + time * 49) * torch.pi).clamp(0, 1) ** 16)[:, None]
            shadow = (0.69 + 0.31 * torch.sigmoid((xx - time * 2.1 + yy * 0.37) * 24))[:, None]
            scene = shadow * scene + spec * scene.square() * 0.26
        if scenario == "exposure" and second_half:
            scene = scene * 1.23 + 0.025
        scene = scene.clamp(0, 1)
        reference = F.avg_pool2d(scene, ss)
        phase_x = radical_inverse(frame + 1, 2) - 0.5
        phase_y = radical_inverse(frame + 1, 3) - 0.5
        if scenario in ("thin_geometry", "foliage", "specular_shadow"):
            point = offset(scene, 0.75 * phase_x * ss, 0.75 * phase_y * ss)[..., 1::ss, 1::ss]
            degraded = gauss_blur(torch.lerp(reference, point, 0.62), 0.63)
        else:
            jittered = offset(scene, 0.55 * phase_x * ss, 0.55 * phase_y * ss)
            degraded = gauss_blur(F.avg_pool2d(jittered, ss), 0.66)
        if scenario == "render_noise":
            noise = torch.randn((count, 1, size, size), generator=gen).to(device)
            degraded = degraded + noise * (0.012 + 0.045 * degraded * (1 - degraded))
        mixed = (visible > 0.05) & (visible < 0.95)
        current = visible >= 0.5
        bg_delta = photos.new_tensor((cx - previous_cam[0], cy - previous_cam[1]))
        fg_delta = photos.new_tensor((ox - previous_object[0], oy - previous_object[1]))
        delta = torch.where(current.permute(0, 2, 3, 1), fg_delta, bg_delta).float()
        warp = grid + delta * (2.0 / size)
        prior = F.grid_sample(previous.float(), warp, mode="nearest", padding_mode="border", align_corners=False) >= 0.5
        uncovered = (prior != current) | mixed
        in_bounds = (warp.abs() < 1 - 3 / size).all(-1).unsqueeze(1)
        valid = ~uncovered & in_bounds
        event = uncovered & in_bounds if scenario == "disocclusion" else torch.zeros_like(uncovered)
        if crossing and scenario in ("exposure", "settings", "cut"):
            event = torch.ones_like(uncovered)
        if crossing and scenario == "cut":
            valid = torch.zeros_like(uncovered)
        sequence.frames.append(q8(degraded))
        sequence.truth.append(q8(reference))
        sequence.warp_previous.append(warp)
        sequence.valid.append(valid)
        sequence.events.append(event)
        sequence.changes.append(crossing and scenario == "settings")
        previous = current
        previous_cam, previous_object = (cx, cy), (ox, oy)
    return sequence
