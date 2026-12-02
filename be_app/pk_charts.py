"""Shared concentration and residual plots for PK analysis and reports."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from be_app.pk_analysis import CONCENTRATION_FACTORS, PKSettings
from be_app.pk_models import predict
from be_app.pk_multiple import PKRegimen, predict_multiple


def pk_profile_figures(snapshot, selected, data=None):
    if data is None:
        data = pd.DataFrame(snapshot["data"])
    sub = data.loc[data.profile_id == selected].sort_values("time_h")
    settings = PKSettings(**snapshot["settings"])
    factor = CONCENTRATION_FACTORS[settings.concentration_unit]
    t = sub.time_h.to_numpy(dtype=float)
    c = sub.concentration.to_numpy(dtype=float) * factor
    models = [m for m in snapshot["models"] if m["profile_id"] == selected]
    regimen = PKRegimen(**snapshot["regimen"]) if snapshot.get("regimen") else None
    for index, label in enumerate(("tuyến tính", "bán log", "phần dư")):
        fig = go.Figure()
        if index < 2:
            plotted = np.isfinite(c) & ~sub.blq.fillna(False).to_numpy(dtype=bool)
            if index == 1:
                plotted &= c > 0
            fig.add_trace(go.Scatter(x=t, y=np.where(plotted, c, np.nan), mode="markers+lines",
                                     name="Quan sát", marker={"size": 8}))
            curve_t = np.linspace(0, max(float(t.max()), .001), 240)
            for model in models:
                model_t = curve_t
                if not model.get("parameters"):
                    model_t = np.asarray(model["time_h"], dtype=float)
                    predicted = np.asarray(model["predicted"], dtype=float)
                elif regimen is None:
                    predicted = predict(model_t, model["parameters"], settings, model["compartments"])
                else:
                    predicted = predict_multiple(regimen.absolute_times(model_t), model["parameters"],
                                                 settings, model["compartments"], regimen)
                valid = predicted > 0 if index == 1 else np.isfinite(predicted)
                fig.add_trace(go.Scatter(x=model_t[valid], y=predicted[valid],
                                         name=f"Dự đoán {model['compartments']} ngăn", mode="lines"))
            fig.update_yaxes(title="Nồng độ (ng/mL)", type="log" if index == 1 else "linear")
            if regimen is not None and regimen.number_doses <= 30:
                lines = ([float(i) * regimen.tau_h for i in range(regimen.number_doses)]
                         if regimen.time_basis == "first_dose" else [0.0])
                for point in lines:
                    if point <= float(t.max()):
                        fig.add_vline(x=point, line_dash="dot", line_color="gray", opacity=.4)
        else:
            for model in models:
                fig.add_trace(go.Scatter(x=model["time_h"], y=model["residuals"], mode="markers",
                                         name=f"Phần dư {model['compartments']} ngăn"))
            fig.add_hline(y=0, line_dash="dash")
            fig.update_yaxes(title="Quan sát − dự đoán (ng/mL)")
        fig.update_layout(xaxis_title="Thời gian (giờ)", legend_title="Chú giải",
                          margin=dict(l=8, r=8, t=12, b=8))
        yield label, fig
