import React, { useCallback, useEffect, useState } from "react";
import { EdButton, apiReq, errorMessage, useApp } from "@oopz/admin-host";

export const uiApiVersion = 1;

interface ScheduledMessageItem {
  id: number | string;
  name: string;
  cron_hour: number;
  cron_minute: number;
  weekdays: string;
  message_text?: string;
  enabled?: boolean;
}

interface ScheduledMessageTemplate {
  key: string;
  name: string;
  cron_hour: number;
  cron_minute: number;
  weekdays: string;
  message_text?: string;
}

interface ReminderItem {
  id: number | string;
  user_id?: string;
  fire_at?: string;
  message_text?: string;
}

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

function fmtWeekdays(wd: string) {
  if (!wd) return "-";
  const days = wd.split(",").map((day) => day.trim());
  if (days.some((day) => !/^[0-6]$/.test(day))) return "星期格式有误";
  const nums = Array.from(new Set(days.map(Number))).sort();
  if (nums.length === 7) return "每天";
  return nums.map((n) => "周" + (WEEKDAYS[n] || n)).join(" · ");
}

export default function SchedulerPage() {
  const { setStatus, toast } = useApp();
  const [scheduled, setScheduled] = useState<ScheduledMessageItem[]>([]);
  const [templates, setTemplates] = useState<ScheduledMessageTemplate[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({
    name: "",
    hour: "8",
    minute: "0",
    weekdays: "0,1,2,3,4,5,6",
    channel: "",
    area: "",
    text: "",
  });

  const load = useCallback(async () => {
    try {
      const [s, t, r] = await Promise.all([
        apiReq<{ items?: ScheduledMessageItem[] }>("/admin/api/scheduled-messages"),
        apiReq<{ items?: ScheduledMessageTemplate[] }>("/admin/api/scheduled-message-templates"),
        apiReq<{ items?: ReminderItem[] }>("/admin/api/reminders"),
      ]);
      setScheduled(s.items || []);
      setTemplates(t.items || []);
      setReminders(r.items || []);
      setStatus("列表已同步", "success");
    } catch (e: unknown) {
      toast(errorMessage(e, "加载定时任务失败"), "error");
    } finally {
      setLoading(false);
    }
  }, [setStatus, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const create = async () => {
    if (!form.name.trim() || !form.channel.trim() || !form.area.trim() || !form.text.trim()) {
      toast("请填写必填项", "warning");
      return;
    }
    try {
      await apiReq("/admin/api/scheduled-messages", {
        method: "POST",
        body: JSON.stringify({
          name: form.name.trim(),
          cron_hour: parseInt(form.hour || "0", 10),
          cron_minute: parseInt(form.minute || "0", 10),
          weekdays: form.weekdays.trim(),
          channel_id: form.channel.trim(),
          area_id: form.area.trim(),
          message_text: form.text.trim(),
        }),
      });
      setForm((f) => ({ ...f, name: "", text: "" }));
      toast("定时任务已创建", "success");
      await load();
    } catch (e: unknown) {
      toast(errorMessage(e, "创建任务失败"), "error");
    }
  };

  const applyTemplate = async (key: string) => {
    if (!form.channel.trim() || !form.area.trim()) {
      toast("请先填写频道 ID 和域 ID", "warning");
      return;
    }
    try {
      await apiReq(`/admin/api/scheduled-message-templates/${encodeURIComponent(key)}/apply`, {
        method: "POST",
        body: JSON.stringify({ channel_id: form.channel.trim(), area_id: form.area.trim() }),
      });
      toast("已从模板创建", "success");
      await load();
    } catch (e: unknown) {
      toast(errorMessage(e, "应用模板失败"), "error");
    }
  };

  return (
    <div className="ed-chapter">
      <div className="ed-chapter-bar">
        <div className="ed-chapter-bar__left">
          <h2 className="ed-chapter-bar__title">定时任务</h2>
        </div>
        <div className="ed-chapter-bar__actions">
          <EdButton size="sm" variant="ghost" onClick={load}>刷新</EdButton>
        </div>
      </div>

      <div className="ed-grid ed-grid--2">
        <section className="ed-cell">
          <div className="ed-label" style={{ marginBottom: 16 }}>
            <span>新建定时消息</span>
          </div>
          <div className="ed-form-grid">
            <div className="ed-field">
              <label className="ed-field__label">任务名称</label>
              <input
                className="ed-input"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="早安消息"
              />
            </div>
            <div className="ed-field">
              <label className="ed-field__label">触发时间</label>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input
                  className="ed-input"
                  type="number"
                  min={0}
                  max={23}
                  value={form.hour}
                  onChange={(e) => setForm({ ...form, hour: e.target.value })}
                />
                <span>:</span>
                <input
                  className="ed-input"
                  type="number"
                  min={0}
                  max={59}
                  value={form.minute}
                  onChange={(e) => setForm({ ...form, minute: e.target.value })}
                />
              </div>
            </div>
            <div className="ed-field ed-field--wide">
              <label className="ed-field__label">星期（0-6，0=周一）</label>
              <input
                className="ed-input"
                value={form.weekdays}
                onChange={(e) => setForm({ ...form, weekdays: e.target.value })}
              />
            </div>
            <div className="ed-field">
              <label className="ed-field__label">频道 ID</label>
              <input
                className="ed-input"
                value={form.channel}
                onChange={(e) => setForm({ ...form, channel: e.target.value })}
              />
            </div>
            <div className="ed-field">
              <label className="ed-field__label">域 ID</label>
              <input
                className="ed-input"
                value={form.area}
                onChange={(e) => setForm({ ...form, area: e.target.value })}
              />
            </div>
            <div className="ed-field ed-field--wide">
              <label className="ed-field__label">消息内容</label>
              <textarea
                className="ed-textarea"
                rows={3}
                value={form.text}
                onChange={(e) => setForm({ ...form, text: e.target.value })}
              />
            </div>
          </div>
          <div style={{ marginTop: 14 }}>
            <EdButton variant="primary" size="sm" onClick={create}>创建任务</EdButton>
          </div>
        </section>

        <section className="ed-cell ed-cell--flush">
          <div className="ed-cell-head">
            <div className="ed-label"><span>预设模板</span></div>
          </div>
          {loading ? (
            <div style={{ padding: 20, display: "grid", gap: 10 }}>
              <div className="ed-skel" style={{ height: 54, borderRadius: 10 }} />
              <div className="ed-skel" style={{ height: 54, borderRadius: 10 }} />
            </div>
          ) : templates.length === 0 ? (
            <div className="ed-empty">暂无模板</div>
          ) : (
            templates.map((t) => (
              <div
                key={t.key}
                style={{ padding: "16px 24px", borderBottom: "1px solid var(--rule)", display: "grid", gap: 8 }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: 14 }}>{t.name}</strong>
                  <span className="ed-tag">
                    {String(t.cron_hour).padStart(2, "0")}:{String(t.cron_minute).padStart(2, "0")} ·{" "}
                    {fmtWeekdays(t.weekdays)}
                  </span>
                </div>
                <div style={{ fontSize: 12.5, color: "var(--ink-faint)" }}>{t.message_text}</div>
                <div style={{ display: "flex", gap: 8 }}>
                  <EdButton
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setForm((f) => ({
                        ...f,
                        name: t.name || "",
                        hour: String(t.cron_hour ?? 8),
                        minute: String(t.cron_minute ?? 0),
                        weekdays: t.weekdays || "0,1,2,3,4,5,6",
                        text: t.message_text || "",
                      }));
                      toast("已套用到表单", "info");
                    }}
                  >
                    套用
                  </EdButton>
                  <EdButton size="sm" variant="primary" onClick={() => applyTemplate(t.key)}>
                    一键创建
                  </EdButton>
                </div>
              </div>
            ))
          )}
        </section>
      </div>

      <section className="ed-cell ed-cell--flush">
        <div className="ed-cell-head">
          <div className="ed-label"><span>定时消息</span></div>
        </div>
        <div className="ed-table-wrap">
          <table className="ed-table">
            <thead>
              <tr>
                <th style={{ width: "7%" }}>ID</th>
                <th style={{ width: "16%" }}>名称</th>
                <th style={{ width: "9%" }}>时间</th>
                <th style={{ width: "16%" }}>星期</th>
                <th style={{ width: "26%" }}>内容</th>
                <th style={{ width: "10%" }}>状态</th>
                <th style={{ width: "16%" }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {!loading && scheduled.length === 0 ? (
                <tr><td colSpan={7} className="ed-empty">暂无定时消息</td></tr>
              ) : (
                scheduled.map((t) => (
                  <tr key={t.id}>
                    <td style={{ fontFamily: "var(--font-mono)" }}>{t.id}</td>
                    <td style={{ color: "var(--ink)", fontWeight: 500 }}>{t.name}</td>
                    <td style={{ fontFamily: "var(--font-mono)" }}>
                      {String(t.cron_hour).padStart(2, "0")}:{String(t.cron_minute).padStart(2, "0")}
                    </td>
                    <td>{fmtWeekdays(t.weekdays)}</td>
                    <td>{(t.message_text || "").slice(0, 48)}</td>
                    <td>
                      <span className={`ed-tag ${t.enabled ? "ed-tag--ok" : "ed-tag--muted"}`}>
                        {t.enabled ? "启用" : "停用"}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 6 }}>
                        <EdButton
                          size="sm"
                          variant="ghost"
                          onClick={async () => {
                            await apiReq(`/admin/api/scheduled-messages/${t.id}/toggle`, {
                              method: "POST",
                              body: "{}",
                            });
                            await load();
                          }}
                        >
                          {t.enabled ? "停用" : "启用"}
                        </EdButton>
                        <EdButton
                          size="sm"
                          variant="danger"
                          onClick={async () => {
                            await apiReq(`/admin/api/scheduled-messages/${t.id}`, { method: "DELETE" });
                            await load();
                          }}
                        >
                          删除
                        </EdButton>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="ed-cell ed-cell--flush">
        <div className="ed-cell-head">
          <div className="ed-label"><span>待执行提醒</span></div>
        </div>
        <div className="ed-table-wrap">
          <table className="ed-table">
            <thead>
              <tr>
                <th style={{ width: "10%" }}>ID</th>
                <th style={{ width: "20%" }}>用户</th>
                <th style={{ width: "22%" }}>触发时间</th>
                <th style={{ width: "48%" }}>内容</th>
              </tr>
            </thead>
            <tbody>
              {!loading && reminders.length === 0 ? (
                <tr><td colSpan={4} className="ed-empty">暂无待执行提醒</td></tr>
              ) : (
                reminders.map((r) => (
                  <tr key={r.id}>
                    <td style={{ fontFamily: "var(--font-mono)" }}>{r.id}</td>
                    <td style={{ fontFamily: "var(--font-mono)" }}>{(r.user_id || "-").slice(0, 12)}</td>
                    <td style={{ fontFamily: "var(--font-mono)" }}>{r.fire_at}</td>
                    <td>{(r.message_text || "").slice(0, 60)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
