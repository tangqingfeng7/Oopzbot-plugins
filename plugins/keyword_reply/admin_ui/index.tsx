import React, { useCallback, useEffect, useState } from "react";
import { EdButton, apiReq, errorMessage, useApp } from "@oopz/admin-host";

export const uiApiVersion = 1;

interface KeywordRepliesResponse {
  ok?: boolean;
  keyword_replies?: Record<string, string>;
}

interface PluginConfigSaveResponse {
  ok?: boolean;
  reload?: string;
}

export default function KeywordReplyPage() {
  const { setStatus, toast } = useApp();
  const [rows, setRows] = useState<{ id: number; key: string; val: string }[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const data = await apiReq<KeywordRepliesResponse>("/admin/api/keyword-replies");
      const entries = Object.entries(data.keyword_replies || {});
      setRows(entries.map(([k, v], i) => ({ id: Date.now() + i, key: k, val: String(v ?? "") })));
      setStatus("已同步", "success");
    } catch (e: unknown) {
      toast(errorMessage(e, "加载关键词回复失败"), "error");
    } finally {
      setLoading(false);
    }
  }, [setStatus, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async () => {
    const obj: Record<string, string> = {};
    for (const r of rows) {
      const k = r.key.trim();
      if (k) obj[k] = r.val;
    }
    try {
      const res = await apiReq<PluginConfigSaveResponse>("/admin/api/plugins/keyword_reply/config", {
        method: "POST",
        body: JSON.stringify({ config: { keyword_replies: obj } }),
      });
      toast(res.reload || "已保存", "success");
      await load();
    } catch (e: unknown) {
      toast(errorMessage(e, "保存失败"), "error");
    }
  };

  return (
    <div className="ed-chapter">
      <div className="ed-chapter-bar">
        <div className="ed-chapter-bar__left">
          <h2 className="ed-chapter-bar__title">关键词回复</h2>
        </div>
        <div className="ed-chapter-bar__actions">
          <EdButton size="sm" variant="ghost" onClick={load}>刷新</EdButton>
          <EdButton size="sm" variant="primary" onClick={save}>保存并生效</EdButton>
        </div>
      </div>

      <section className="ed-cell" style={{ flex: 1 }}>
        {loading ? (
          <div style={{ display: "grid", gap: 10, maxWidth: 920 }}>
            {[0, 1, 2].map((idx) => (
              <div key={idx} className="ed-skel" style={{ height: 38, borderRadius: 10 }} />
            ))}
          </div>
        ) : (
          <div style={{ display: "grid", gap: 10, maxWidth: 920 }}>
            {rows.map((r) => (
              <div key={r.id} style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <input
                  className="ed-input"
                  style={{ flex: 0.36 }}
                  placeholder="关键词"
                  value={r.key}
                  onChange={(e) =>
                    setRows((prev) => prev.map((x) => (x.id === r.id ? { ...x, key: e.target.value } : x)))
                  }
                />
                <input
                  className="ed-input"
                  style={{ flex: 0.64 }}
                  placeholder="回复内容"
                  value={r.val}
                  onChange={(e) =>
                    setRows((prev) => prev.map((x) => (x.id === r.id ? { ...x, val: e.target.value } : x)))
                  }
                />
                <EdButton
                  size="sm"
                  variant="danger"
                  onClick={() => setRows((prev) => prev.filter((x) => x.id !== r.id))}
                >
                  删除
                </EdButton>
              </div>
            ))}
            <div>
              <EdButton
                size="sm"
                variant="ghost"
                onClick={() => setRows((prev) => [...prev, { id: Date.now(), key: "", val: "" }])}
              >
                + 添加关键词
              </EdButton>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
