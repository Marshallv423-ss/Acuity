import json
a=json.load(open('research/claude_val_motion_adaptive.json')); f=json.load(open('research/claude_val_motion_fixed.json'))
keys=("Acuity spatial","Acuity temporal","Acuity fast")
print(f"{'scenario':16s} {'input':>7s} " + " ".join(f"{k.split()[1]+' fix/adapt MC':>24s}" for k in keys) + "  | spatial lpips fix/adapt | grad fix/adapt | best competitor MC")
tot={k:[0,0] for k in keys}
for s in a:
    row=f"{s:16s} {a[s]['Input']['motion_compensated']:7.2f} "
    for k in keys:
        row+=f"{f[s][k]['motion_compensated']:12.2f}{a[s][k]['motion_compensated']:12.2f}"
        tot[k][0]+=f[s][k]['motion_compensated']; tot[k][1]+=a[s][k]['motion_compensated']
    comp=min((v['motion_compensated'],n) for n,v in a[s].items() if n not in ("Input",*keys) and not n.startswith("Acuity") and not n.startswith("Original") and "temporal" not in n.lower())
    row+=f"  | {f[s]['Acuity spatial']['lpips']:.4f}/{a[s]['Acuity spatial']['lpips']:.4f} | {f[s]['Acuity spatial']['gradient_rmse']:.2f}/{a[s]['Acuity spatial']['gradient_rmse']:.2f} | {comp[0]:.2f} {comp[1]}"
    print(row)
print("mean", {k:(round(v[0]/len(a),3),round(v[1]/len(a),3)) for k,v in tot.items()})
