import React, { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { AnimatedNumber, EdButton, apiReq, errorMessage, useApp } from "@oopz/admin-host";

export const uiApiVersion = 1;

interface DailyStatPoint {
  date: string;
  total: number;
}

interface RankingItem {
  user_id?: string;
  display_name?: string;
  total: number;
}

const RANK_TITLES = [
  { min: 1000, label: "宇宙级话痨", color: "#e6c27a" },
  { min: 200, label: "群聊永动机", color: "#c084fc" },
  { min: 100, label: "话痨之王", color: "#818cf8" },
  { min: 50, label: "社交牛逼症", color: "#fb923c" },
  { min: 20, label: "活跃分子", color: "#fbbf24" },
  { min: 5, label: "冒泡选手", color: "#6ee7b7" },
  { min: 1, label: "潜水偷看", color: "#38bdf8" },
  { min: 0, label: "查无此人", color: "#94a3b8" },
];

export default function ActivityPage() {
  const { setStatus, toast } = useApp();
  const [overview, setOverview] = useState({ today_messages: 0, week_messages: 0, active_users_today: 0 });
  const [daily, setDaily] = useState<DailyStatPoint[]>([]);
  const [ranking, setRanking] = useState<RankingItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [ov, d, r] = await Promise.all([
        apiReq<{ today_messages?: number; week_messages?: number; active_users_today?: number }>(
          "/admin/api/message-stats/overview",
        ),
        apiReq<{ daily?: DailyStatPoint[] }>("/admin/api/message-stats/daily?days=14"),
        apiReq<{ ranking?: RankingItem[] }>("/admin/api/message-stats/ranking?days=7&limit=10"),
      ]);
      setOverview({
        today_messages: ov.today_messages || 0,
        week_messages: ov.week_messages || 0,
        active_users_today: ov.active_users_today || 0,
      });
      setDaily(d.daily || []);
      setRanking(r.ranking || []);
      setStatus("活跃统计已同步", "success");
    } catch (e: unknown) {
      toast(errorMessage(e, "加载活跃统计失败"), "error");
    } finally {
      setLoading(false);
    }
  }, [setStatus, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const hasDailyData = daily.some((x) => x.total > 0);
  const maxDaily = Math.max(1, ...daily.map((x) => x.total));
  const maxRank = Math.max(1, ...ranking.map((x) => x.total));

  const svgW = 560;
  const svgH = 210;
  const padX = 16;
  const padY = 18;
  const pts = daily.map((d, i) => {
    const x = daily.length > 1 ? padX + (i / (daily.length - 1)) * (svgW - padX * 2) : svgW / 2;
    const y = svgH - padY - (d.total / maxDaily) * (svgH - padY * 2);
    return { x, y, ...d };
  });
  const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
  const areaPath = pts.length
    ? `${linePath} L ${pts[pts.length - 1].x.toFixed(1)} ${svgH - padY} L ${pts[0].x.toFixed(1)} ${svgH - padY} Z`
    : "";

  return (
    <div className="ed-chapter">
      <div className="ed-chapter-bar">
        <div className="ed-chapter-bar__left">
          <h2 className="ed-chapter-bar__title">活跃统计</h2>
        </div>
        <div className="ed-chapter-bar__actions">
          <EdButton size="sm" variant="ghost" onClick={load}>刷新</EdButton>
        </div>
      </div>

      <div className="ed-grid ed-grid--3">
        <div className="ed-cell">
          <div className="ed-label"><span>今日消息</span></div>
          <div className="ed-num-lg"><AnimatedNumber value={overview.today_messages} /></div>
        </div>
        <div className="ed-cell">
          <div className="ed-label"><span>本周消息</span></div>
          <div className="ed-num-lg"><AnimatedNumber value={overview.week_messages} /></div>
        </div>
        <div className="ed-cell">
          <div className="ed-label"><span>今日活跃</span></div>
          <div className="ed-num-lg"><AnimatedNumber value={overview.active_users_today} /></div>
        </div>
      </div>

      <div className="ed-grid ed-grid--2">
        <section className="ed-cell">
          <div className="ed-label" style={{ marginBottom: 14 }}>
            <span>14 天消息趋势</span>
          </div>
          {loading ? (
            <div className="ed-skel" style={{ height: 220, borderRadius: 12 }} />
          ) : pts.length === 0 || !hasDailyData ? (
            <div className="ed-empty">暂无趋势数据</div>
          ) : (
            <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: "100%", height: 220, display: "block" }}>
              <defs>
                <linearGradient id="edAreaGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#0a84ff" stopOpacity="0.32" />
                  <stop offset="100%" stopColor="#0a84ff" stopOpacity="0" />
                </linearGradient>
              </defs>
              {[0.25, 0.5, 0.75, 1].map((r) => (
                <line
                  key={r}
                  x1={padX}
                  x2={svgW - padX}
                  y1={svgH - padY - r * (svgH - padY * 2)}
                  y2={svgH - padY - r * (svgH - padY * 2)}
                  stroke="rgba(255,255,255,0.08)"
                />
              ))}
              <path d={areaPath} fill="url(#edAreaGrad)" />
              <motion.path
                d={linePath}
                fill="none"
                stroke="#409cff"
                strokeWidth={2.2}
                strokeLinecap="round"
                strokeLinejoin="round"
                initial={{ pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
              />
              {pts.map((p) => (
                <g key={p.date}>
                  <circle cx={p.x} cy={p.y} r={3.5} fill="#ffffff" stroke="#0a84ff" strokeWidth={1.5} />
                  <title>{`${p.date}: ${p.total}`}</title>
                </g>
              ))}
            </svg>
          )}
        </section>

        <section className="ed-cell">
          <div className="ed-label" style={{ marginBottom: 14 }}>
            <span>活跃排行</span>
          </div>
          {loading ? (
            <div style={{ display: "grid", gap: 12 }}>
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="ed-skel" style={{ height: 22, borderRadius: 6 }} />
              ))}
            </div>
          ) : ranking.length === 0 ? (
            <div className="ed-empty">暂无排行数据</div>
          ) : (
            <div style={{ display: "grid", gap: 12 }}>
              {ranking.map((r, i) => (
                <div
                  key={r.user_id || i}
                  style={{ display: "grid", gridTemplateColumns: "110px 1fr 48px", gap: 12, alignItems: "center" }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: 13 }}>
                    {r.display_name || (r.user_id || "").slice(0, 8)}
                  </span>
                  <div style={{ height: 7, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden", position: "relative" }}>
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${Math.max(4, (r.total / maxRank) * 100)}%` }}
                      transition={{ duration: 0.55, delay: i * 0.03, ease: [0.22, 1, 0.36, 1] }}
                      style={{
                        height: "100%",
                        borderRadius: 999,
                        background: i === 0 ? "var(--accent)" : "rgba(245, 245, 247, 0.72)",
                      }}
                    />
                  </div>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, textAlign: "right", color: "var(--ink-faint)" }}>
                    {r.total}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="ed-cell ed-cell--flush" style={{ flex: 1 }}>
        <div className="ed-table-wrap">
          <table className="ed-table">
            <thead>
              <tr>
                <th style={{ width: "10%" }}>NO.</th>
                <th style={{ width: "36%" }}>用户</th>
                <th style={{ width: "20%" }}>消息数</th>
                <th style={{ width: "34%" }}>称号</th>
              </tr>
            </thead>
            <tbody>
              {!loading && ranking.length === 0 ? (
                <tr><td colSpan={4} className="ed-empty">暂无数据</td></tr>
              ) : (
                ranking.map((r, i) => {
                  const title =
                    RANK_TITLES.find((t) => (r.total || 0) >= t.min) || RANK_TITLES[RANK_TITLES.length - 1];
                  return (
                    <tr key={r.user_id || i}>
                      <td>
                        <span className={`ed-rank-num${i < 3 ? " ed-rank-num--top" : ""}`}>
                          {String(i + 1).padStart(2, "0")}
                        </span>
                      </td>
                      <td style={{ color: "var(--ink)", fontWeight: 500 }}>
                        {r.display_name || (r.user_id || "").slice(0, 12)}
                      </td>
                      <td style={{ fontFamily: "var(--font-mono)" }}>{r.total}</td>
                      <td>
                        <span className="ed-tag" style={{ borderColor: title.color, color: title.color }}>
                          {title.label}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
