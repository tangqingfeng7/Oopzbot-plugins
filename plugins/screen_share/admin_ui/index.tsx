import React, { useCallback, useEffect, useState } from "react";
import { AnimatedNumber, EdButton, apiReq, copyText, errorMessage, useApp } from "@oopz/admin-host";

export const uiApiVersion = 1;

interface ScreenShareItem {
  id: string;
  channel: string;
  channel_name?: string;
  area: string;
  area_name?: string;
  presenter_uid: string;
  presenter_name?: string;
  ready_at?: number | string;
  viewer_url?: string;
}

export default function ScreenSharePage() {
  const { setStatus, toast, confirm } = useApp();
  const [shares, setShares] = useState<ScreenShareItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const data = await apiReq<{ shares?: ScreenShareItem[] }>("/admin/api/screen-shares");
      const list = Array.isArray(data.shares) ? data.shares : [];
      setShares(list);
      setStatus(list.length ? `活动共享 ${list.length}` : "暂无共享", "success");
    } catch (e: unknown) {
      toast(errorMessage(e, "加载屏幕共享列表失败"), "error");
    } finally {
      setLoading(false);
    }
  }, [setStatus, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const stopOne = async (s: ScreenShareItem) => {
    const ok = await confirm(
      "结束屏幕共享",
      `确认结束 ${s.presenter_name || s.presenter_uid} 在「${s.channel_name || s.channel}」的屏幕共享？`,
      { okText: "结束共享" },
    );
    if (!ok) return;
    try {
      await apiReq(`/admin/api/screen-shares/${encodeURIComponent(s.id)}/stop`, {
        method: "POST",
        body: "{}",
      });
      toast("屏幕共享已结束", "warning");
      await load();
    } catch (e: unknown) {
      toast(errorMessage(e, "结束共享失败"), "error");
    }
  };

  return (
    <div className="ed-chapter">
      <div className="ed-chapter-bar">
        <div className="ed-chapter-bar__left">
          <h2 className="ed-chapter-bar__title">屏幕共享</h2>
        </div>
        <div className="ed-chapter-bar__actions">
          <EdButton size="sm" variant="ghost" onClick={load}>刷新</EdButton>
        </div>
      </div>

      <div className="ed-grid ed-grid--2">
        <div className="ed-cell">
          <div className="ed-label"><span>正在共享</span></div>
          <div className="ed-num-lg"><AnimatedNumber value={shares.length} /></div>
        </div>
        <div className="ed-cell">
          <div className="ed-label"><span>链接权限</span></div>
          <div className="ed-num-md">会话有效</div>
        </div>
      </div>

      <section className="ed-cell ed-cell--flush" style={{ flex: 1 }}>
        {loading ? (
          <div style={{ padding: 24, display: "grid", gap: 12 }}>
            <div className="ed-skel" style={{ height: 56, borderRadius: 12 }} />
            <div className="ed-skel" style={{ height: 56, borderRadius: 12 }} />
          </div>
        ) : shares.length === 0 ? (
          <div className="ed-empty">当前没有正在进行的屏幕共享</div>
        ) : (
          shares.map((s) => (
            <div
              key={s.id}
              style={{ padding: "20px 28px", borderBottom: "1px solid var(--rule)", display: "grid", gap: 12 }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span className="ed-live-dot ed-live-dot--success" />
                  <strong style={{ fontSize: 15 }}>{s.channel_name || s.channel}</strong>
                  <span className="ed-tag">{s.area_name || s.area}</span>
                  <span className="ed-tag">{s.presenter_name || s.presenter_uid}</span>
                </div>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--ink-faint)" }}>
                  {s.ready_at ? new Date(Number(s.ready_at) * 1000).toLocaleString("zh-CN", { hour12: false }) : "-"}
                </span>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <input className="ed-input ed-input--mono" style={{ flex: 1, minWidth: 220 }} readOnly value={s.viewer_url || ""} />
                <EdButton
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    await copyText(s.viewer_url || "");
                    toast("观看链接已复制", "success");
                  }}
                >
                  复制
                </EdButton>
                <a className="ed-btn ed-btn--primary ed-btn--sm" href={s.viewer_url} target="_blank" rel="noreferrer">
                  <span>打开</span>
                </a>
                <EdButton size="sm" variant="danger" onClick={() => stopOne(s)}>结束共享</EdButton>
              </div>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
