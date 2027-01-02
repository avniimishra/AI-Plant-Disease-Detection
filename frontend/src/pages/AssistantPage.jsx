import { useMemo, useState } from 'react'
import { useLocation } from 'react-router-dom'
import DiseaseChatbot from '../components/DiseaseChatbot.jsx'
import { formatClassName } from '../utils/predictions.js'

// Canonical PlantVillage-style class keys (mirrors backend KB). Kept local so the
// assistant works without an extra endpoint; backend still resolves/grounds by key.
const DISEASE_OPTIONS = [
  'Apple___Apple_scab',
  'Apple___Black_rot',
  'Apple___Cedar_apple_rust',
  'Apple___healthy',
  'Blueberry___healthy',
  'Cherry_(including_sour)___Powdery_mildew',
  'Cherry_(including_sour)___healthy',
  'Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot',
  'Corn_(maize)___Common_rust_',
  'Corn_(maize)___Northern_Leaf_Blight',
  'Corn_(maize)___healthy',
  'Grape___Black_rot',
  'Grape___Esca_(Black_Measles)',
  'Grape___Leaf_blight_(Isariopsis_Leaf_Spot)',
  'Grape___healthy',
  'Orange___Haunglongbing_(Citrus_greening)',
  'Peach___Bacterial_spot',
  'Peach___healthy',
  'Pepper,_bell___Bacterial_spot',
  'Pepper,_bell___healthy',
  'Potato___Early_blight',
  'Potato___Late_blight',
  'Potato___healthy',
  'Raspberry___healthy',
  'Soybean___healthy',
  'Squash___Powdery_mildew',
  'Strawberry___Leaf_scorch',
  'Strawberry___healthy',
  'Tomato___Bacterial_spot',
  'Tomato___Early_blight',
  'Tomato___Late_blight',
  'Tomato___Leaf_Mold',
  'Tomato___Septoria_leaf_spot',
  'Tomato___Spider_mites Two-spotted_spider_mite',
  'Tomato___Target_Spot',
  'Tomato___Tomato_Yellow_Leaf_Curl_Virus',
  'Tomato___Tomato_mosaic_virus',
  'Tomato___healthy',
]

const QUICK_PROMPTS = [
  { label: 'Identify symptoms', text: 'What symptoms should I look for and how can I confirm it?' },
  { label: 'Organic treatment', text: 'What organic or low-impact treatments do you recommend first?' },
  { label: 'Chemical options', text: 'What chemical treatment options exist and what safety precautions apply?' },
  { label: 'Prevention plan', text: 'How can I prevent this disease from coming back next season?' },
]

export default function AssistantPage() {
  const location = useLocation()
  const initialDisease = location.state?.diseaseClass || ''
  const [selectedDisease, setSelectedDisease] = useState(initialDisease)
  const [chatKey, setChatKey] = useState(0)
  const [externalPrompt, setExternalPrompt] = useState(null)

  const selectedLabel = useMemo(
    () => (selectedDisease ? formatClassName(selectedDisease) : 'any plant disease'),
    [selectedDisease],
  )

  const handlePrompt = (text) => {
    setExternalPrompt({ id: Date.now(), text })
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="rounded-3xl bg-gradient-to-br from-leaf-800 via-leaf-700 to-leaf-500 p-7 text-white shadow-sm sm:p-10 dark:from-[#16301f] dark:via-[#1d4a2d] dark:to-[#2d6a42]">
        <p className="text-xs font-semibold uppercase tracking-widest text-leaf-100">PlantGuard AI Assistant</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">Disease Advisory Chatbot</h1>
        <p className="mt-2 max-w-2xl text-sm text-leaf-50 sm:text-base">
          Ask about symptoms, causes, organic or chemical treatments, and prevention. Answers are grounded in the local
          plant-disease knowledge base using our RAG engine (runs locally, no paid API key required).
        </p>
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <DiseaseChatbot
            key={`${chatKey}-${selectedDisease || 'none'}`}
            initialDisease={selectedDisease}
            diseaseOptions={DISEASE_OPTIONS}
            showDiseaseSelector={true}
            externalPrompt={externalPrompt}
          />
        </div>

        <aside className="space-y-5">
          <section className="rounded-2xl border border-leaf-100 bg-white p-5 shadow-sm dark:border-white/10 dark:bg-[#16241b]">
            <h2 className="text-sm font-semibold text-leaf-900 dark:text-leaf-50">Current context</h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              {selectedDisease ? (
                <>
                  Focused on <span className="font-semibold text-leaf-800 dark:text-leaf-200">{selectedLabel}</span>.
                </>
              ) : (
                <>No disease selected. Pick one in the chat or ask a specific question.</>
              )}
            </p>
            {selectedDisease && (
              <button
                type="button"
                onClick={() => {
                  setSelectedDisease('')
                  setChatKey(0)
                }}
                className="btn-secondary mt-3 !px-3 !py-1.5 !text-xs"
              >
                Clear context
              </button>
            )}
          </section>

          <section className="rounded-2xl border border-leaf-100 bg-white p-5 shadow-sm dark:border-white/10 dark:bg-[#16241b]">
            <h2 className="text-sm font-semibold text-leaf-900 dark:text-leaf-50">Quick starter prompts</h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Click any prompt to send it straight to the assistant.</p>
            <div className="mt-3 flex flex-col gap-2">
              {QUICK_PROMPTS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => handlePrompt(p.text)}
                  className="rounded-xl border border-leaf-100 bg-leaf-50/60 px-3 py-2.5 text-left transition-colors hover:border-leaf-300 hover:bg-leaf-50 dark:border-white/10 dark:bg-white/[0.03] dark:hover:border-leaf-700 dark:hover:bg-white/[0.06]"
                >
                  <span className="block text-xs font-semibold text-leaf-800 dark:text-leaf-200">{p.label}</span>
                  <span className="mt-0.5 block text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">{p.text}</span>
                </button>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-amber-100 bg-amber-50/60 p-5 dark:border-amber-900/40 dark:bg-amber-950/20">
            <h2 className="text-sm font-semibold text-amber-900 dark:text-amber-200">Safety note</h2>
            <p className="mt-2 text-xs leading-relaxed text-amber-800 dark:text-amber-300/90">
              Recommendations are informational. Confirm the diagnosis in the field before acting. Always follow product
              labels and local regulations, and consult your local agricultural extension for crop-specific guidance.
            </p>
          </section>
        </aside>
      </div>
    </div>
  )
}
