import { useEffect, useMemo, useRef, useState } from 'react'
import api, { getErrorMessage } from '../api/client.js'
import { formatClassName } from '../utils/predictions.js'

const STARTER_SUGGESTIONS = [
  'What are the symptoms of this disease?',
  'What organic treatments do you recommend?',
  'How can I prevent this in the future?',
]

function BotAvatar() {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-leaf-600 text-white shadow-sm">
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
        <path
          d="M12 3v2m-5 6h10a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2Zm2 3h.01M15 14h.01M9 19h6"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
      </svg>
    </div>
  )
}

function UserAvatar() {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-200">
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
        <path
          d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
      </svg>
    </div>
  )
}

function MessageBubble({ message, onSuggestion }) {
  const isUser = message.role === 'user'
  const [showSources, setShowSources] = useState(false)

  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      {isUser ? <UserAvatar /> : <BotAvatar />}
      <div className={`max-w-[85%] sm:max-w-[78%] ${isUser ? 'items-end' : 'items-start'} flex flex-col`}>
        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
            isUser
              ? 'rounded-tr-md bg-leaf-600 text-white'
              : 'rounded-tl-md border border-leaf-100 bg-white text-slate-700 dark:border-white/10 dark:bg-[#1a2a20] dark:text-slate-200'
          }`}
        >
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>

        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-2 w-full">
            <button
              type="button"
              onClick={() => setShowSources((v) => !v)}
              className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-leaf-700 hover:text-leaf-800 dark:text-leaf-300 dark:hover:text-leaf-200"
            >
              <svg
                viewBox="0 0 24 24"
                className={`h-3.5 w-3.5 transition-transform ${showSources ? 'rotate-90' : ''}`}
                fill="none"
                aria-hidden="true"
              >
                <path d="m9 6 6 6-6 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              </svg>
              {showSources ? 'Hide' : 'Show'} sources ({message.sources.length})
            </button>
            {showSources && (
              <div className="mt-2 space-y-2 rounded-xl border border-leaf-100 bg-leaf-50/60 p-3 dark:border-white/10 dark:bg-white/[0.03]">
                {message.sources.map((s, idx) => (
                  <div key={`${s.disease_key || idx}-${idx}`} className="text-xs text-slate-600 dark:text-slate-300">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-leaf-800 dark:text-leaf-200">
                        {formatClassName(s.disease_key || s.disease_name || 'Source')}
                      </span>
                      {typeof s.score === 'number' && (
                        <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-slate-500 ring-1 ring-leaf-100 dark:bg-white/5 dark:text-slate-400 dark:ring-white/10">
                          relevance {(s.score * 100).toFixed(0)}%
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                      {s.crop ? `${s.crop} - ` : ''}
                      {s.disease_name || ''}
                    </p>
                  </div>
                ))}
                <p className="pt-1 text-[10px] text-slate-400 dark:text-slate-500">
                  Grounded in the local PlantGuard knowledge base (RAG retrieval).
                </p>
              </div>
            )}
          </div>
        )}

        {!isUser && message.suggestions && message.suggestions.length > 0 && onSuggestion && (
          <div className="mt-3 flex flex-wrap gap-2">
            {message.suggestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => onSuggestion(q)}
                className="rounded-full border border-leaf-200 bg-leaf-50 px-3 py-1.5 text-left text-[11px] font-medium text-leaf-800 transition-colors hover:border-leaf-300 hover:bg-leaf-100 dark:border-white/10 dark:bg-white/[0.04] dark:text-leaf-200 dark:hover:bg-white/[0.08]"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        <span className={`mt-1 px-1 text-[10px] text-slate-400 dark:text-slate-500 ${isUser ? 'text-right' : 'text-left'}`}>
          {isUser ? 'You' : 'PlantGuard Assistant'}
        </span>
      </div>
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="flex gap-3">
      <BotAvatar />
      <div className="rounded-2xl rounded-tl-md border border-leaf-100 bg-white px-4 py-3 shadow-sm dark:border-white/10 dark:bg-[#1a2a20]">
        <div className="flex items-center gap-1.5" aria-label="Assistant is typing">
          <span className="h-2 w-2 animate-bounce rounded-full bg-leaf-400 [animation-delay:-0.2s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-leaf-400 [animation-delay:-0.1s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-leaf-400" />
        </div>
      </div>
    </div>
  )
}

export default function DiseaseChatbot({
  initialDisease = '',
  diseaseOptions = [],
  showDiseaseSelector = true,
  compact = false,
  externalPrompt = null,
}) {
  const [diseaseClass, setDiseaseClass] = useState(initialDisease || '')
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState(() => [
    {
      id: 'welcome',
      role: 'assistant',
      content:
        "Hi! I'm the PlantGuard AI assistant. I can explain plant disease symptoms, causes, organic/chemical treatments, and prevention tips using our local disease knowledge base. Select a disease (or ask directly) and I'll ground my answers in the relevant entry.",
      suggestions: STARTER_SUGGESTIONS,
      sources: [],
    },
  ])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const listRef = useRef(null)
  const inputRef = useRef(null)
  const lastExternalPromptId = useRef(null)
  const latestStateRef = useRef({ diseaseClass, messages, loading })

  useEffect(() => {
    latestStateRef.current = { diseaseClass, messages, loading }
  }, [diseaseClass, messages, loading])

  useEffect(() => {
    const el = listRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, loading])

  const activeDiseaseLabel = useMemo(() => {
    if (!diseaseClass) return 'No disease selected'
    return formatClassName(diseaseClass)
  }, [diseaseClass])

  const sendMessage = async (text) => {
    const { diseaseClass: activeDisease, messages: currentMessages, loading: isLoading } = latestStateRef.current
    const trimmed = (text || '').trim()
    if (!trimmed || isLoading) return
    setError('')

    const userMsg = { id: `u-${Date.now()}`, role: 'user', content: trimmed }
    const nextMessages = [...currentMessages, userMsg]
    latestStateRef.current.messages = nextMessages
    latestStateRef.current.loading = true
    setMessages(nextMessages)
    setInput('')
    setLoading(true)

    try {
      const history = nextMessages
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .slice(-10)
        .map((m) => ({ role: m.role, content: m.content }))

      const { data } = await api.post('/chat', {
        message: trimmed,
        disease_class: activeDisease || null,
        history,
      })

      const assistantMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: data?.reply || 'I could not generate a response.',
        sources: Array.isArray(data?.sources) ? data.sources : [],
        suggestions: Array.isArray(data?.suggested_questions) ? data.suggested_questions : [],
      }
      setMessages((prev) => [...prev, assistantMsg])

      if (!activeDisease && data?.disease_class) {
        setDiseaseClass(data.disease_class)
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Could not reach the assistant. Please try again.'))
    } finally {
      latestStateRef.current.loading = false
      setLoading(false)
      inputRef.current?.focus()
    }
  }

  useEffect(() => {
    if (externalPrompt?.text && externalPrompt?.id && externalPrompt.id !== lastExternalPromptId.current) {
      lastExternalPromptId.current = externalPrompt.id
      sendMessage(externalPrompt.text)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalPrompt?.id])

  const handleSubmit = (e) => {
    e.preventDefault()
    sendMessage(input)
  }

  const handleSuggestion = (q) => {
    sendMessage(q)
  }

  const handleReset = () => {
    const fresh = [
      {
        id: `welcome-${Date.now()}`,
        role: 'assistant',
        content: diseaseClass
          ? `Chat reset. I'm ready to answer questions about **${formatClassName(diseaseClass)}**. What would you like to know?`
          : "Chat reset. Select a disease or ask a question and I'll answer using the local PlantGuard knowledge base.",
        suggestions: STARTER_SUGGESTIONS,
        sources: [],
      },
    ]
    latestStateRef.current.messages = fresh
    setMessages(fresh)
    setError('')
    inputRef.current?.focus()
  }

  return (
    <div className={`flex flex-col rounded-2xl border border-leaf-100 bg-white shadow-sm dark:border-white/10 dark:bg-[#16241b] ${compact ? '' : 'min-h-[640px]'}`}>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-leaf-100 px-5 py-4 dark:border-white/10">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-leaf-100 text-leaf-700 dark:bg-leaf-900/40 dark:text-leaf-300">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
              <path
                d="M8 10h8m-8 4h5m-7 7 2.5-2.5H17a3 3 0 0 0 3-3V7a3 3 0 0 0-3-3H7a3 3 0 0 0-3 3v8a3 3 0 0 0 2 2.5V21Z"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <div>
            <h2 className="text-base font-semibold text-leaf-900 dark:text-leaf-50">PlantGuard AI Assistant</h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Grounded answers from the local disease knowledge base (RAG) - no paid API
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden rounded-full bg-leaf-50 px-3 py-1 text-[11px] font-medium text-leaf-800 ring-1 ring-leaf-100 dark:bg-white/5 dark:text-leaf-200 dark:ring-white/10 sm:inline-flex">
            {activeDiseaseLabel}
          </span>
          <button type="button" onClick={handleReset} className="btn-secondary !px-3 !py-1.5 !text-xs">
            Reset chat
          </button>
        </div>
      </div>

      {showDiseaseSelector && (
        <div className="border-b border-leaf-100 bg-leaf-50/40 px-5 py-3 dark:border-white/10 dark:bg-white/[0.02]">
          <label htmlFor="disease-select" className="mb-1.5 block text-xs font-semibold text-leaf-800 dark:text-leaf-200">
            Disease context (optional but recommended)
          </label>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <select
              id="disease-select"
              value={diseaseClass}
              onChange={(e) => setDiseaseClass(e.target.value)}
              className="field-input !py-2 !text-sm sm:max-w-md"
            >
              <option value="">Auto-detect from my question</option>
              {diseaseOptions.map((key) => (
                <option key={key} value={key}>
                  {formatClassName(key)}
                </option>
              ))}
            </select>
            {diseaseClass && (
              <button
                type="button"
                onClick={() => setDiseaseClass('')}
                className="text-xs font-medium text-slate-500 hover:text-leaf-700 dark:text-slate-400 dark:hover:text-leaf-300"
              >
                Clear selection
              </button>
            )}
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
            Pick the predicted disease to get the most relevant, grounded advice.
          </p>
        </div>
      )}

      <div
        ref={listRef}
        className={`flex-1 space-y-5 overflow-y-auto px-4 py-5 sm:px-5 ${compact ? 'max-h-[420px] min-h-[280px]' : 'min-h-[320px]'}`}
        aria-live="polite"
      >
        {messages.map((m) => (
          <MessageBubble key={m.id} message={m} onSuggestion={!loading ? handleSuggestion : undefined} />
        ))}
        {loading && <TypingIndicator />}
      </div>

      {error && (
        <div className="mx-4 mb-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300 sm:mx-5" role="alert">
          {error}
        </div>
      )}

      <div className="border-t border-leaf-100 px-4 py-4 dark:border-white/10 sm:px-5">
        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          <div className="flex-1">
            <label htmlFor="chat-message" className="sr-only">
              Ask about plant disease
            </label>
            <textarea
              id="chat-message"
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSubmit(e)
                }
              }}
              rows={2}
              placeholder={diseaseClass ? `Ask about ${formatClassName(diseaseClass)}...` : 'Ask about symptoms, treatment, or prevention...'}
              className="field-input !min-h-[52px] resize-none !py-3"
              disabled={loading}
            />
          </div>
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="btn-primary !h-[52px] !px-4 sm:!px-5"
            aria-label="Send message"
          >
            {loading ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            ) : (
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
                <path
                  d="M22 2 11 13m11-11-7 20-4-9-9-4 20-7Z"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
            <span className="hidden sm:inline">Send</span>
          </button>
        </form>
        <p className="mt-2 text-[11px] text-slate-400 dark:text-slate-500">
          Advice is informational and grounded in the local knowledge base. Confirm before applying chemicals.
        </p>
      </div>
    </div>
  )
}
