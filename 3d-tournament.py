# pip install dash plotly pandas requests

import os, time
from io import BytesIO
from datetime import datetime
import requests
import pandas as pd
import plotly.express as px
from dash import Dash, dcc, html, dash_table
from dash.dependencies import Input, Output

DATA_URL = "https://docs.google.com/spreadsheets/d/1c2IkaK9iFRRfE5hy8eHzn-YrDt9LSMUN32Jv51Mbt7k/export?format=csv&gid=0"
PENDING_OUTCOMES = {"", "tbd"}

players = ["adam", "matteo", "justin", "charles", "ryan", "mike"]
games = [
    "rocket League", "league of legends", "Fifa", "StarCraft ii",
    "counterstrike 2", "overwatch 2", "ssx tricky",
    "chess", "beat saber", "smash bros (melee)", "wii bowling",
]
player_set_lower = {p.lower(): p for p in players}
p_index = {p: i for i, p in enumerate(players)}
g_index = {g: i for i, g in enumerate(games)}
g_lower_to_canon = {g.lower(): g for g in games}

def fetch_csv_bytes() -> bytes:
    r = requests.get(DATA_URL, timeout=5)
    r.raise_for_status()
    return r.content

def load_matches() -> pd.DataFrame:
    csv_bytes = fetch_csv_bytes()
    df = pd.read_csv(BytesIO(csv_bytes), dtype=str, encoding="utf-8")
    df.columns = df.columns.str.strip().str.lower()
    for col in ("person_a", "person_b", "game", "outcome"):
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip()
    return df

def build_figure(df: pd.DataFrame, saved_camera=None):
    df = df.copy()
    df["person_a_l"] = df["person_a"].str.lower()
    df["person_b_l"] = df["person_b"].str.lower()
    df["game_l"]     = df["game"].str.lower()
    df["outcome_l"]  = df["outcome"].fillna("").astype(str).str.strip().str.lower()

    decided_mask = ~df["outcome_l"].isin(PENDING_OUTCOMES)

    df_vis = df[
        decided_mask &
        df["person_a_l"].isin(players) &
        df["person_b_l"].isin(players) &
        df["game_l"].isin(g_lower_to_canon.keys())
    ].copy()

    df_vis["person_a_c"] = df_vis["person_a_l"].map(player_set_lower)
    df_vis["person_b_c"] = df_vis["person_b_l"].map(player_set_lower)
    df_vis["game_c"]     = df_vis["game_l"].map(g_lower_to_canon)

    df_vis["x_idx"] = df_vis["person_a_c"].map(p_index)
    df_vis["y_idx"] = df_vis["person_b_c"].map(p_index)
    df_vis["z_idx"] = df_vis["game_c"].map(g_index)

    fig = px.scatter_3d(
        df_vis,
        x="x_idx", y="y_idx", z="z_idx",
        color="game_c",
        opacity=0.9,
        custom_data=df_vis[["person_a_c", "person_b_c", "game_c", "outcome"]],
    )
    fig.update_traces(
        marker=dict(size=5),
        hovertemplate="<b>%{customdata[0]}</b> vs <b>%{customdata[1]}</b><br>"
                      "Game: %{customdata[2]}<br>"
                      "Outcome: %{customdata[3]}<extra></extra>"
    )
    fig.update_layout(
        scene=dict(
            xaxis=dict(title="Person A", tickmode="array",
                       tickvals=list(range(len(players))), ticktext=players),
            yaxis=dict(title="Person B", tickmode="array",
                       tickvals=list(range(len(players))), ticktext=players),
            zaxis=dict(title="Game", tickmode="array",
                       tickvals=list(range(len(games))), ticktext=games),
            camera=saved_camera or None,
        ),
        title="All matches (Live from Google Sheets)",
        margin=dict(l=0, r=0, t=40, b=0),
        uirevision="keep",
    )
    for i, tr in enumerate(fig.data):
        tr.uid = f"trace-{i}"
    return fig

def build_leaderboard(df: pd.DataFrame):
    outcomes = df["outcome"].str.lower()
    wins = {p: 0 for p in players}
    for val in outcomes:
        if val in player_set_lower:
            wins[player_set_lower[val]] += 1
    lb = pd.DataFrame([{"player": p, "wins": wins[p]} for p in players])
    lb = lb.sort_values(by=["wins", "player"], ascending=[False, True]).reset_index(drop=True)
    lb.index = lb.index + 1
    lb.reset_index(inplace=True)
    lb.rename(columns={"index": "rank"}, inplace=True)
    return lb

app = Dash(__name__)
app.layout = html.Div(
    [
        html.Div(
            [
                dcc.Graph(id="matches-graph", style={"height": "94vh", "width": "100%"}),
                html.Div(id="status", style={"padding":"6px 0", "fontSize":"12px", "opacity":0.75})
            ],
            style={"flex": "3", "minWidth": 0}
        ),
        html.Div(
            [
                html.H3("Live Leaderboard", style={"margin":"8px 0 4px 0"}),
                dash_table.DataTable(
                    id="leaderboard",
                    columns=[
                        {"name": "Rank", "id": "rank"},
                        {"name": "Player", "id": "player"},
                        {"name": "Wins", "id": "wins"},
                    ],
                    data=[],
                    style_table={"height": "calc(100vh - 60px)", "overflowY": "auto"},
                    style_cell={"padding": "6px", "fontFamily": "Segoe UI, Roboto, sans-serif"},
                    style_header={"fontWeight": "bold"},
                    sort_action="native",
                ),
                dcc.Interval(id="interval", interval=5000, n_intervals=0),
            ],
            style={"flex": "1", "padding": "8px", "borderLeft": "1px solid #eee",
                   "height": "100vh", "boxSizing": "border-box", "overflow":"hidden"}
        ),
    ],
    style={"display": "flex", "flexDirection": "row", "margin": 0, "padding": 0}
)

@app.callback(
    Output("matches-graph", "figure"),
    Output("leaderboard", "data"),
    Output("status", "children"),
    Input("interval", "n_intervals"),
    prevent_initial_call=False
)
def refresh(_):
    df = load_matches()
    fig = build_figure(df)
    lb = build_leaderboard(df)
    status = f"Source: Google Sheets CSV | fetched: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | rows: {len(df)} | with outcome: {(df['outcome'].str.len() > 0).sum() if 'outcome' in df.columns else 0}"
    return fig, lb.to_dict("records"), status

if __name__ == "__main__":
    app.run(debug=True)

app = Dash(__name__)
server = app.server