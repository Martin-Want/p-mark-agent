"use client";

import { FormEvent, useMemo, useState } from "react";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
};

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export default function Home() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content:
        "欢迎来到 PMark AI Agent。上传规程、手顺书、台账等文件后即可开始提问。",
    },
  ]);
  const [pending, setPending] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [question, setQuestion] = useState("");
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);

  const canSend = useMemo(
    () => question.trim().length > 0 && !pending,
    [pending, question],
  );

  const handleUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setUploadMessage(null);

    const formData = new FormData();
    Array.from(files).forEach((file) => formData.append("files", file));

    try {
      const res = await fetch(`${API_BASE}/upload`, {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const detail = await res.json();
        throw new Error(detail?.detail || "上传失败");
      }
      const body = await res.json();
      setUploadMessage(`已入库 ${body.chunks} 个分块。`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "上传失败";
      setUploadMessage(msg);
    } finally {
      setUploading(false);
    }
  };

  const sendQuestion = async (evt: FormEvent) => {
    evt.preventDefault();
    if (!canSend) return;

    const userMessage: ChatMessage = { role: "user", content: question };
    setMessages((prev) => [...prev, userMessage]);
    setQuestion("");
    setPending(true);

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: userMessage.content }),
      });
      if (!res.ok) {
        const detail = await res.json();
        throw new Error(detail?.detail || "回答失败");
      }
      const body = await res.json();
      const botMessage: ChatMessage = {
        role: "assistant",
        content: body.answer,
        sources: body.sources,
      };
      setMessages((prev) => [...prev, botMessage]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "回答失败";
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `出错了：${msg}`,
        },
      ]);
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="app-shell">
      <section className="panel panel-strong">
        <div className="header">
          <div>
            <div style={{ fontSize: 18, fontWeight: 700 }}>PMark AI Agent</div>
            <div style={{ color: "var(--muted)", fontSize: 13 }}>
              知识库上传 & 版本化入口
            </div>
          </div>
          <span className="badge">RAG + ChatGPT</span>
        </div>

        <div className="upload-area">
          <div style={{ fontWeight: 600 }}>上传文件</div>
          <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 6 }}>
            支持 pdf / docx / xls(x) / md / txt；上传后自动切分并入库。
          </p>
          <input
            type="file"
            multiple
            onChange={(e) => handleUpload(e.target.files)}
            disabled={uploading}
          />
          {uploadMessage && (
            <p style={{ color: "var(--muted)", marginTop: 8 }}>{uploadMessage}</p>
          )}
        </div>

        <div style={{ marginTop: 14 }}>
          <div style={{ fontWeight: 600, marginBottom: 8 }}>使用建议</div>
          <ul style={{ color: "var(--muted)", lineHeight: 1.6, paddingLeft: 18 }}>
            <li>先上传当前规程、手顺书、台账或审计记录。</li>
            <li>提问时注明条文、日期或部门，召回会更精准。</li>
            <li>回答会给出引用来源，便于审计留痕。</li>
          </ul>
        </div>
      </section>

      <section className="panel chat-window">
        <div className="header">
          <div style={{ fontSize: 18, fontWeight: 700 }}>聊天与检索</div>
          <span style={{ color: "var(--muted)", fontSize: 13 }}>
            API: {API_BASE}
          </span>
        </div>

        <div className="messages">
          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`bubble ${msg.role === "user" ? "bubble-user" : "bubble-bot"}`}
            >
              <div>{msg.content}</div>
              {msg.sources && msg.sources.length > 0 && (
                <div className="sources">引用: {msg.sources.join(" · ")}</div>
              )}
            </div>
          ))}
          {pending && (
            <div className="bubble bubble-bot">
              <div>正在思考…</div>
            </div>
          )}
        </div>

        <form className="input-row" onSubmit={sendQuestion}>
          <textarea
            placeholder="问：例如“最新 JIS Q 15001 对内部审计的要求是什么？”"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={pending}
          />
          <button className="button" type="submit" disabled={!canSend}>
            发送
          </button>
        </form>
      </section>
    </div>
  );
}
