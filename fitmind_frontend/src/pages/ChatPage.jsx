// pages/ChatPage.jsx
import { useEffect, useRef, useState, useCallback } from 'react'
import { chat as chatApi } from '../services/api.js'
import { Send, Plus, Trash2, MessageCircle, Bot, User, Mic, Square, Zap } from 'lucide-react'

const SUGERENCIAS = [
  '¿Qué me toca entrenar hoy?',
  '¿Cuántas calorías llevo hoy?',
  '¿Para qué sirve la creatina?',
  '¿Cuánta proteína necesito?',
  'Muéstrame mi balance calórico',
]

// ── Palabras clave que activan el wake word ──────────────────────────────────
const WAKE_WORDS = ['fitmind', 
  'fit mind', 
  'fitmaind',
  'hitman',     // <-- ¡Aquí está el culpable!
  'hit man',
  'feed mind',
  'firme',
  'sed mind']

function detectsWakeWord(text) {
  const lower = text.toLowerCase().trim()
  return WAKE_WORDS.some(w => lower.includes(w))
}

// ── Renderizador de Markdown simple ─────────────────────────────────────────
function MarkdownText({ content }) {
  if (!content) return null

  const lines = content.split('\n')

  return (
    <div className="markdown-body">
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="mt-2" />

        const numberedMatch = line.match(/^(\d+)\.\s+(.*)/)
        if (numberedMatch) {
          return (
            <div key={i} className="flex gap-2 my-1">
              <span className="text-brand-400 font-semibold shrink-0 w-5 text-right">
                {numberedMatch[1]}.
              </span>
              <span>{renderInline(numberedMatch[2])}</span>
            </div>
          )
        }

        const bulletMatch = line.match(/^[-•*]\s+(.*)/)
        if (bulletMatch) {
          return (
            <div key={i} className="flex gap-2 my-1">
              <span className="text-brand-400 shrink-0 mt-0.5">•</span>
              <span>{renderInline(bulletMatch[1])}</span>
            </div>
          )
        }

        const headingMatch = line.match(/^#{1,3}\s+(.*)/)
        if (headingMatch) {
          return (
            <p key={i} className="font-semibold text-white mt-3 mb-1">
              {renderInline(headingMatch[1])}
            </p>
          )
        }

        return <p key={i} className="my-0.5 leading-relaxed">{renderInline(line)}</p>
      })}
    </div>
  )
}

function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i} className="text-white font-semibold">{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={i} className="bg-gray-700 text-brand-300 px-1 py-0.5 rounded text-xs font-mono">
          {part.slice(1, -1)}
        </code>
      )
    }
    return <span key={i}>{part}</span>
  })
}

// ── Burbuja de mensaje ───────────────────────────────────────────────────────
function MessageBubble({ msg }) {
  const isUser = msg.role === 'user'
  const isTyping = msg.typing

  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'} items-end`}>
      <div className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 ${
        isUser ? 'bg-brand-500' : 'bg-gray-700 ring-1 ring-gray-600'
      }`}>
        {isUser
          ? <User size={13} className="text-white" />
          : <Zap size={13} className="text-brand-400" />
        }
      </div>

      <div className={`max-w-[78%] rounded-2xl px-4 py-3 text-sm ${
        isUser
          ? 'bg-brand-500 text-white rounded-br-sm'
          : 'bg-gray-800/80 text-gray-100 rounded-bl-sm border border-gray-700/50'
      }`}>
        {isTyping ? (
          <div className="flex items-center gap-1.5 py-0.5 px-1">
            <span className="w-1.5 h-1.5 bg-brand-400 rounded-full typing-dot" />
            <span className="w-1.5 h-1.5 bg-brand-400 rounded-full typing-dot" />
            <span className="w-1.5 h-1.5 bg-brand-400 rounded-full typing-dot" />
          </div>
        ) : isUser ? (
          <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
        ) : (
          <MarkdownText content={msg.content} />
        )}
      </div>
    </div>
  )
}

// ── Panel lateral de sesiones ────────────────────────────────────────────────
function SessionsPanel({ sessions, activeId, onSelect, onNew, onDelete }) {
  return (
    <div className="w-56 bg-gray-900 border-r border-gray-800 flex flex-col shrink-0">
      <div className="p-3 border-b border-gray-800">
        <button
          onClick={onNew}
          className="w-full flex items-center gap-2 px-3 py-2 bg-brand-500 hover:bg-brand-600 text-white rounded-lg text-sm font-medium transition-colors"
        >
          <Plus size={15} />
          Nueva conversación
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {sessions.length === 0 ? (
          <p className="text-gray-600 text-xs text-center py-4">Sin conversaciones</p>
        ) : (
          sessions.map(s => (
            <div
              key={s.id}
              className={`group flex items-center justify-between px-3 py-2 rounded-lg cursor-pointer transition-colors ${
                s.id === activeId ? 'bg-gray-800 text-white' : 'text-gray-400 hover:bg-gray-800 hover:text-white'
              }`}
              onClick={() => onSelect(s.id)}
            >
              <div className="min-w-0">
                <p className="text-xs font-medium truncate">{s.titulo || 'Conversación'}</p>
                <p className="text-xs text-gray-600 mt-0.5">
                  {new Date(s.ultimo_mensaje).toLocaleDateString('es-MX', { day: '2-digit', month: 'short' })}
                </p>
              </div>
              <button
                onClick={e => { e.stopPropagation(); onDelete(s.id) }}
                className="text-gray-700 hover:text-red-400 opacity-0 group-hover:opacity-100 transition-all ml-1 shrink-0"
              >
                <Trash2 size={13} />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

// ── Componente principal ─────────────────────────────────────────────────────
export default function ChatPage() {
  const [messages, setMessages]       = useState([])
  const [sessions, setSessions]       = useState([])
  const [sessionId, setSessionId]     = useState(null)
  const [input, setInput]             = useState('')
  const [sending, setSending]         = useState(false)
  const [recording, setRecording]     = useState(false)
  const [pendingVoice, setPendingVoice] = useState(null)
  const [isAwakeUI, setIsAwakeUI]     = useState(false) // Estado visual para el "Te escucho..."

  const bottomRef       = useRef(null)
  const inputRef        = useRef(null)
  const mediaRecorderRef = useRef(null)
  const audioChunksRef  = useRef([])
  const speakNextRef    = useRef(false)
  const lastSpokenId    = useRef(null)

  // Referencias para la lógica de voz Siri-like
  const isAwakeRef      = useRef(false)
  const awakeTimeoutRef = useRef(null)
  
  // Sincronizar el estado visual con la referencia lógica
  const setAwakeState = useCallback((status) => {
    isAwakeRef.current = status
    setIsAwakeUI(status)
  }, [])

  useEffect(() => {
    chatApi.getSessions().then(setSessions).catch(() => setSessions([]))
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // ── TTS — Hablar las respuestas de la IA ─────────────────────────────────
  // ── TTS - Hablar siempre que la IA responda ─────────────────────────────
  useEffect(() => {
    const last = messages[messages.length - 1]
    
    // Solo si el último mensaje es de la IA y YA TERMINÓ de escribirse (typing: false)
    if (!last || last.role !== 'assistant' || last.typing) return
    
    // Evitar que hable el mismo mensaje dos veces
    if (lastSpokenId.current === last.id) return
    lastSpokenId.current = last.id

    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel() // Cancelar si estaba hablando algo anterior
      
      const utterance = new SpeechSynthesisUtterance(last.content)
      utterance.lang = 'es-MX'
      utterance.rate = 1.05 // Un poquito más rápido para que suene más natural
      utterance.pitch = 1
      
      // Opcional: configurar una voz más agradable si está disponible
      window.speechSynthesis.speak(utterance)
    }
  }, [messages])

  // ── Enviar mensaje principal (Para texto o comandos automáticos) ────────
  const handleSend = useCallback(async (text, fromVoice = false) => {
    const msg = (text || input).trim()
    if (!msg || sending) return

    if (fromVoice) speakNextRef.current = true

    const userMsg = { id: Date.now(), role: 'user', content: msg }
    setMessages(p => [...p, userMsg])
    setInput('')
    setPendingVoice(null)
    setSending(true)

    const typingId = Date.now() + 1
    setMessages(p => [...p, { id: typingId, role: 'assistant', typing: true, content: '' }])

    try {
      const res = await chatApi.sendMessage(msg, sessionId)
      if (!sessionId) {
        setSessionId(res.session_id)
        chatApi.getSessions().then(setSessions).catch(() => {})
      }
      setMessages(p => p.map(m =>
        m.id === typingId
          ? { id: typingId, role: 'assistant', content: res.response }
          : m
      ))
    } catch (err) {
      setMessages(p => p.map(m =>
        m.id === typingId
          ? { id: typingId, role: 'assistant', content: `Algo salió mal: ${err.message}` }
          : m
      ))
    } finally {
      setSending(false)
      inputRef.current?.focus()
    }
  }, [input, sending, sessionId])

  // Truco para tener siempre la versión más fresca de handleSend en el useEffect
  const latestHandleSend = useRef(handleSend)
  useEffect(() => {
    latestHandleSend.current = handleSend
  }, [handleSend])

  // ── Wake Word & Escucha Pasiva tipo Siri ─────────────────────────────────
  // ── Wake Word & Escucha Pasiva Total ─────────────────────────────────────
  const handleWakeWordDetected = useCallback((command = "") => {
    // Si ya tienes un comando (ej: "FitMind qué onda"), lo enviamos directo a la IA
    if (command.length > 2) {
      latestHandleSend.current(command, true);
    } else {
      // Si solo dijiste "FitMind", saludamos y activamos el modo escucha
      const greetId = Date.now();
      const responseText = '¡Hola! Soy FitMind, te escucho.';
      
      setMessages(p => [...p, { id: greetId, role: 'assistant', content: responseText }]);
      
      // FORZAR HABLA: El navegador lo hará si ya interactuaste una vez con la web
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(responseText);
        utterance.lang = 'es-MX';
        window.speechSynthesis.speak(utterance);
      }
      
      setAwakeState(true);
      clearTimeout(awakeTimeoutRef.current);
      awakeTimeoutRef.current = setTimeout(() => setAwakeState(false), 8000);
    }
  }, []);

  // ── Wake Word & Escucha Pasiva (Hard Reset) ──────────────────────────────
  // ── Wake Word & Escucha Pasiva (Versión Unificada y Sincronizada) ────────
  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return;

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true; // Permite captar el audio en tiempo real
    recognition.lang = 'es-MX';

    recognition.onresult = (event) => {
      // 1. Si la IA está hablando, ignoramos la entrada para evitar bucles
      if (window.speechSynthesis && window.speechSynthesis.speaking) return;

      const lastResult = event.results[event.results.length - 1];
      const transcript = lastResult[0].transcript.toLowerCase().trim();
      
      console.log("🗣️ Escuchando:", transcript);

      // 2. Si detectamos palabra clave, nos despertamos
      if (detectsWakeWord(transcript)) {
        console.log("⚡ ¡Despertando!");
        handleWakeWordDetected();
      } 
      // 3. Si ya estamos despiertos, capturamos el comando
      else if (isAwakeRef.current && lastResult.isFinal) {
        console.log("🚀 Enviando comando:", transcript);
        latestHandleSend.current(transcript, true);
        setAwakeState(false); // Volvemos a dormir después de enviar
      }
    };

    recognition.onerror = (e) => {
      if (e.error !== 'no-speech') console.log("⚠️ Error voz:", e.error);
    };
    
    recognition.start();
    return () => recognition.stop();
  }, [handleWakeWordDetected, setAwakeState]); // Es importante agregar [messages] a las dependencias

 useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    
    if (!SpeechRecognition) {
      console.error("❌ Tu navegador no soporta el reconocimiento de voz pasivo. Por favor usa Google Chrome o Edge.");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.lang = 'es-MX';

    // Nos avisa cuando arranca bien
    recognition.onstart = () => {
      console.log("🟢 Micrófono encendido en segundo plano. Listo para escuchar 'Fitmind'...");
    };

    // Nos avisa si hay un error (ej. permisos denegados)
    recognition.onerror = (event) => {
      // Ignoramos errores de red comunes que ocurren al pausar/reanudar
      if (event.error === 'network' || event.error === 'no-speech') {
        return; 
      }
      console.error("🔴 Error en el micrófono:", event.error);
    };

    recognition.onresult = (event) => {
      if (window.speechSynthesis && window.speechSynthesis.speaking) return;

      const current = event.resultIndex;
      const transcript = event.results[current][0].transcript;
      const lowerTranscript = transcript.toLowerCase().trim();
      
      // 👇 ESTO ES CLAVE: Te mostrará en consola exactamente qué escuchó
      console.log("🗣️ Escuché:", lowerTranscript); 
      
      if (detectsWakeWord(lowerTranscript)) {
        console.log("⚡ ¡Palabra clave detectada!"); // Confirmación
        
        let command = lowerTranscript;
        WAKE_WORDS.forEach(w => { command = command.replace(w, '') });
        command = command.trim();

        if (command.length > 2) {
          latestHandleSend.current(command, true);
          setAwakeState(false);
          clearTimeout(awakeTimeoutRef.current);
        } else {
          handleWakeWordDetected();
          setAwakeState(true);
          
          clearTimeout(awakeTimeoutRef.current);
          awakeTimeoutRef.current = setTimeout(() => {
            setAwakeState(false);
            console.log("💤 Me vuelvo a dormir por inactividad...");
          }, 8000);
        }
      } else if (isAwakeRef.current) {
        if (transcript.trim().length > 1) {
          console.log("🚀 Enviando comando a la IA:", transcript.trim());
          latestHandleSend.current(transcript.trim(), true);
          setAwakeState(false);
          clearTimeout(awakeTimeoutRef.current);
        }
      }
    };

    recognition.onend = () => {
      if (!recording) {
        try { recognition.start(); } catch (e) {}
      }
    };

    if (!recording) {
      try { recognition.start(); } catch (e) {}
    }

    return () => {
      recognition.onend = null;
      recognition.stop();
    };
  }, [recording, handleWakeWordDetected, setAwakeState]);

  // ── Lógica de Sesiones y Funciones Manuales de Voz ───────────────────────
  const handleNew = () => {
    setSessionId(null)
    setMessages([])
    setPendingVoice(null)
    inputRef.current?.focus()
  }

  const handleSelectSession = (id) => {
    setSessionId(id)
    setMessages([{
      id: 'info',
      role: 'assistant',
      content: 'Conversación retomada. ¿En qué te ayudo?',
    }])
    inputRef.current?.focus()
  }

  const handleDeleteSession = async (id) => {
    try {
      await chatApi.deleteSession(id)
      setSessions(p => p.filter(s => s.id !== id))
      if (id === sessionId) handleNew()
    } catch (err) {
      alert(err.message)
    }
  }

  // Grabar audio manualmente (si el usuario presiona el botón físico)
  const handleStartRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      audioChunksRef.current = []
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data)
      }
      recorder.onstop = () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' })
        stream.getTracks().forEach(track => track.stop())
        handleSendVoice(audioBlob)
      }
      recorder.start()
      mediaRecorderRef.current = recorder
      setRecording(true)
    } catch (err) {
      alert('No se pudo acceder al micrófono: ' + err.message)
    }
  }

  const handleStopRecording = () => {
    mediaRecorderRef.current?.stop()
    setRecording(false)
  }

  const handleSendVoice = async (audioBlob) => {
    setSending(true)
    const typingId = Date.now()
    setMessages(p => [...p, { id: typingId, role: 'assistant', typing: true, content: '' }])

    try {
      const res = await chatApi.sendVoiceMessage(audioBlob, sessionId)

      setMessages(p => p.filter(m => m.id !== typingId))
      
      setInput('')
      setPendingVoice(null)
      const userMsg = { id: Date.now(), role: 'user', content: res.transcription }
      setMessages(p => [...p, userMsg])

      if (!sessionId && res.session_id) {
        setSessionId(res.session_id)
        chatApi.getSessions().then(setSessions).catch(() => {})
      }

      speakNextRef.current = true
      const aiMsg = { id: Date.now() + 1, role: 'assistant', content: res.response }
      setMessages(p => [...p, aiMsg])

    } catch (err) {
      setMessages(p => p.map(m =>
        m.id === typingId
          ? { id: typingId, role: 'assistant', content: `Error al transcribir: ${err.message}` }
          : m
      ))
    } finally {
      setSending(false)
    }
  }

  const handleConfirmVoice = () => {
    if (pendingVoice) {
      handleSend(input, true)
    }
  }

  const handleCancelVoice = () => {
    setInput('')
    setPendingVoice(null)
  }

  return (
    <div className="flex h-screen bg-gray-950">
      <SessionsPanel
        sessions={sessions}
        activeId={sessionId}
        onSelect={handleSelectSession}
        onNew={handleNew}
        onDelete={handleDeleteSession}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-gray-800 flex items-center justify-between bg-gray-900/60 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-brand-500 rounded-xl flex items-center justify-center shadow-lg shadow-brand-500/20">
              <Zap size={16} className="text-white" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">FitMind IA</p>
              <p className="text-xs text-brand-400">● En línea</p>
            </div>
          </div>
          
          {/* Badge dinámico de escucha Siri */}
          <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-all duration-300 ${
            isAwakeUI 
              ? 'bg-green-500/20 text-green-400 border border-green-500/40 shadow-[0_0_10px_rgba(34,197,94,0.3)]' 
              : 'bg-brand-500/15 text-brand-400 border border-brand-500/30'
          }`}>
            <span className={`w-1.5 h-1.5 rounded-full animate-pulse ${isAwakeUI ? 'bg-green-400' : 'bg-brand-400'}`} />
            {isAwakeUI ? '¡Te escucho! Dime...' : 'Escuchando "FitMind"...'}
          </div>
        </div>

        {/* Mensajes */}
        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-4">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center px-6">
              <div className="w-16 h-16 bg-gray-800 rounded-2xl flex items-center justify-center mb-5 ring-1 ring-gray-700">
                <MessageCircle size={30} className="text-brand-400" />
              </div>
              <h3 className="text-white font-semibold text-lg mb-1">FitMind IA</h3>
              <p className="text-gray-500 text-sm mb-2">
                Tu asistente personal de nutrición y entrenamiento.
              </p>
              <p className="text-gray-600 text-xs mb-7">
                Di <span className="text-brand-400 font-medium">"FitMind"</span> en cualquier momento para hablar.
              </p>
              <div className="flex flex-wrap gap-2 justify-center max-w-md">
                {SUGERENCIAS.map(s => (
                  <button
                    key={s}
                    onClick={() => handleSend(s)}
                    className="px-3 py-1.5 bg-gray-800 hover:bg-gray-700 border border-gray-700 hover:border-brand-500/40 rounded-full text-xs text-gray-300 hover:text-white transition-all"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map(msg => <MessageBubble key={msg.id} msg={msg} />)
          )}
          <div ref={bottomRef} />
        </div>

        {/* Banner de voz pendiente (botón manual) */}
        {pendingVoice && (
          <div className="mx-5 mb-2 flex items-center gap-2 px-3 py-2 bg-brand-500/10 border border-brand-500/30 rounded-xl text-xs text-brand-300">
            <Mic size={13} className="shrink-0" />
            <span className="flex-1 truncate">Transcrito: "{pendingVoice.transcription}"</span>
            <button onClick={handleConfirmVoice} className="text-brand-400 hover:text-white font-medium transition-colors">Enviar</button>
            <span className="text-brand-600">·</span>
            <button onClick={handleCancelVoice} className="text-gray-500 hover:text-gray-300 transition-colors">Cancelar</button>
          </div>
        )}

        {/* Input */}
        <div className="px-5 pb-4 pt-2 border-t border-gray-800 bg-gray-900/40">
          <div className="flex gap-2 items-end">
            <textarea
              ref={inputRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  pendingVoice ? handleConfirmVoice() : handleSend()
                }
              }}
              placeholder='Escribe o di "FitMind" al aire...'
              rows={1}
              className="flex-1 bg-gray-800 border border-gray-700 focus:border-brand-500 rounded-xl px-4 py-3 text-white text-sm placeholder-gray-500 focus:outline-none resize-none transition-all"
              style={{ minHeight: '44px', maxHeight: '120px' }}
            />

            <button
              onClick={recording ? handleStopRecording : handleStartRecording}
              disabled={sending && !recording}
              title={recording ? 'Detener grabación manual' : 'Grabar manualmente'}
              className={`w-11 h-11 rounded-xl flex items-center justify-center transition-all shrink-0 text-white disabled:opacity-40 ${
                recording
                  ? 'bg-red-500 hover:bg-red-600 animate-pulse shadow-lg shadow-red-500/30'
                  : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              {recording ? <Square size={15} /> : <Mic size={16} />}
            </button>

            <button
              onClick={() => pendingVoice ? handleConfirmVoice() : handleSend()}
              disabled={sending || (!input.trim() && !pendingVoice)}
              className="w-11 h-11 bg-brand-500 hover:bg-brand-600 disabled:opacity-30 text-white rounded-xl flex items-center justify-center transition-all shrink-0 shadow-lg shadow-brand-500/20"
            >
              <Send size={15} />
            </button>
          </div>

          <p className="text-xs text-gray-600 mt-2 text-center">
            FitMind IA responde basándose en evidencia científica y tu perfil personal.
          </p>
        </div>
      </div>
    </div>
  )
}