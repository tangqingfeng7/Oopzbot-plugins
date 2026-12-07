import React, { useCallback, useEffect, useRef, useState } from "react";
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
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [saving, setSaving] = useState(false);

  const loadSeqRef = useRef(0);
  const editVersionRef = useRef(0);
  const nextIdRef = useRef(1);
  const loadedRef = useRef(false);

  const allocId = () => {
    const id = nextIdRef.current;
    nextIdRef.current += 1;
    return id;
  };

  const mutateRows = (updater: (prev: { id: number; key: string; val: string }[]) => { id: number; key: string; val: string }[]) => {
    editVersionRef.current += 1;
    setRows(updater);
  };

  const load = useCallback(async (expectedEditVersion?: number) => {
    const seq = ++loadSeqRef.current;
    if (!loadedRef.current) {
      setLoading(true);
    }
    try {
      const data = await apiReq<KeywordRepliesResponse>("/admin/api/keyword-replies");
      if (seq !== loadSeqRef.current) return;
      if (expectedEditVersion !== undefined && editVersionRef.current !== expectedEditVersion) {
        return;
      }
      const entries = Object.entries(data.keyword_replies || {});
      setRows(entries.map(([k, v]) => ({ id: allocId(), key: k, val: String(v ?? "") })));
      loadedRef.current = true;
      setLoaded(true);
      setLoadError("");
      setStatus("已同步", "success");
    } catch (e: unknown) {
      if (seq !== loadSeqRef.current) return;
      const msg = errorMessage(e, "加载关键词回复失败");
      if (!loadedRef.current) {
        setLoadError(msg);
        setStatus("加载失败", "error");
      }
      toast(msg, "error");
    } finally {
      if (seq === loadSeqRef.current) {
        setLoading(false);
      }
    }
  }, [setStatus, toast]);

  useEffect(() => {
    void load();
    return () => {
      loadSeqRef.current += 1;
    };
  }, [load]);

  const refresh = () => {
    const refreshVersion = ++editVersionRef.current;
    void load(refreshVersion);
  };

  const save = async () => {
    if (!loaded || saving) return;
    const obj: Record<string, string> = {};
    const seen = new Map<string, { index: number; raw: string }>();
    for (let idx = 0; idx < rows.length; idx += 1) {
      const r = rows[idx];
      const k = r.key.trim();
      if (!k || !r.val.trim()) continue;
      const normalized = k.toLowerCase();
      const conflict = seen.get(normalized);
      if (conflict) {
        toast(
          `第 ${conflict.index + 1} 行（${conflict.raw}）与第 ${idx + 1} 行（${k}）关键词重复（忽略大小写），请先修改`,
          "error",
        );
        return;
      }
      seen.set(normalized, { index: idx, raw: k });
      obj[k] = r.val;
    }

    const saveVersion = editVersionRef.current;
    setSaving(true);
    let saved = false;
    try {
      const res = await apiReq<PluginConfigSaveResponse>("/admin/api/plugins/keyword_reply/config", {
        method: "POST",
        body: JSON.stringify({ config: { keyword_replies: obj } }),
      });
      saved = true;
      toast(res.reload || "已保存", "success");
    } catch (e: unknown) {
      toast(errorMessage(e, "保存失败"), "error");
    } finally {
      setSaving(false);
    }
    if (saved) {
      void load(saveVersion);
    }
  };

  return (
    <div className="ed-chapter">
      <div className="ed-chapter-bar">
        <div className="ed-chapter-bar__left">
          <h2 className="ed-chapter-bar__title">关键词回复</h2>
        </div>
        <div className="ed-chapter-bar__actions">
          <EdButton size="sm" variant="ghost" onClick={refresh} disabled={saving}>刷新</EdButton>
          <EdButton size="sm" variant="primary" onClick={save} disabled={!loaded || loading || saving}>
            {saving ? "保存中…" : "保存并生效"}
          </EdButton>
        </div>
      </div>

      <section className="ed-cell" style={{ flex: 1 }}>
        {loading ? (
          <div style={{ display: "grid", gap: 10, maxWidth: 920 }}>
            {[0, 1, 2].map((idx) => (
              <div key={idx} className="ed-skel" style={{ height: 38, borderRadius: 10 }} />
            ))}
          </div>
        ) : !loaded ? (
          <div className="ed-empty" style={{ display: "grid", gap: 12, justifyItems: "center", padding: "32px 16px" }}>
            <div>{loadError || "未能加载关键词回复，请先刷新后再编辑保存"}</div>
            <EdButton size="sm" variant="ghost" onClick={refresh}>重新加载</EdButton>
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
                    mutateRows((prev) => prev.map((x) => (x.id === r.id ? { ...x, key: e.target.value } : x)))
                  }
                />
                <input
                  className="ed-input"
                  style={{ flex: 0.64 }}
                  placeholder="回复内容"
                  value={r.val}
                  onChange={(e) =>
                    mutateRows((prev) => prev.map((x) => (x.id === r.id ? { ...x, val: e.target.value } : x)))
                  }
                />
                <EdButton
                  size="sm"
                  variant="danger"
                  onClick={() => mutateRows((prev) => prev.filter((x) => x.id !== r.id))}
                >
                  删除
                </EdButton>
              </div>
            ))}
            <div>
              <EdButton
                size="sm"
                variant="ghost"
                onClick={() => mutateRows((prev) => [...prev, { id: allocId(), key: "", val: "" }])}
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
