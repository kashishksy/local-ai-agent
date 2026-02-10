import { useState, useRef, useEffect } from 'react'
import { Send, Loader, User, Bot, ChevronDown, ChevronUp } from 'lucide-react'
import axios from 'axios'

export default function ChatInterface({ currentFile }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const messagesEndRef = useRef(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const sendMessage = async (e) => {
    e.preventDefault()
    if (!input.trim() || loading) return

    const userMessage = input.trim()
    setInput('')

    // Add user message to chat
    setMessages(prev => [...prev, { role: 'user', content: userMessage }])
    setLoading(true)

    try {
      const response = await axios.post('/api/chat', {
        message: userMessage
      })

      if (response.data.success) {
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: response.data.answer,
          steps: response.data.steps || []
        }])
      } else {
        setMessages(prev => [...prev, {
          role: 'error',
          content: response.data.error || 'Something went wrong'
        }])
      }
    } catch (err) {
      setMessages(prev => [...prev, {
        role: 'error',
        content: err.response?.data?.error || 'Failed to get response'
      }])
    } finally {
      setLoading(false)
    }
  }

  const exampleQueries = [
    "What columns are in this dataset?",
    "Show me a summary of the data",
    "What's the average sales by region?",
    "What's the average sales in the East?",
    "Show me rows where sales > 500"
  ]

  return (
    <div className="chat-interface">
      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="empty-state">
            <Bot size={48} className="bot-icon" />
            <h2>Ready to analyze your data!</h2>
            <p>Upload a file and ask me anything about it.</p>
            
            {currentFile && (
              <div className="example-queries">
                <p>Try asking:</p>
                {exampleQueries.map((query, idx) => (
                  <button
                    key={idx}
                    className="example-query"
                    onClick={() => setInput(query)}
                  >
                    {query}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          messages.map((msg, idx) => (
            <MessageBubble key={idx} message={msg} />
          ))
        )}
        
        {loading && (
          <div className="message message-assistant">
            <div className="message-icon">
              <Bot size={20} />
            </div>
            <div className="message-content">
              <Loader className="spinning" size={20} />
              <span className="thinking">Analyzing...</span>
            </div>
          </div>
        )}
        
        <div ref={messagesEndRef} />
      </div>

      <form onSubmit={sendMessage} className="chat-input-form">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={currentFile ? "Ask about your data..." : "Upload a file first..."}
          disabled={loading || !currentFile}
          className="chat-input"
        />
        <button
          type="submit"
          disabled={!input.trim() || loading || !currentFile}
          className="send-button"
        >
          <Send size={20} />
        </button>
      </form>
    </div>
  )
}

function MessageBubble({ message }) {
  const [stepsExpanded, setStepsExpanded] = useState(false)

  return (
    <div className={`message message-${message.role}`}>
      <div className="message-icon">
        {message.role === 'user' ? <User size={20} /> : <Bot size={20} />}
      </div>
      <div className="message-content">
        <div 
          className="message-text"
          dangerouslySetInnerHTML={{ 
            __html: message.content.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
              .replace(/\n/g, '<br/>')
          }}
        />
        
        {message.steps && message.steps.length > 0 && (
          <div className="steps-container">
            <button 
              className="steps-toggle"
              onClick={() => setStepsExpanded(!stepsExpanded)}
            >
              {stepsExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              View steps ({message.steps.length})
            </button>
            
            {stepsExpanded && (
              <div className="steps-list">
                {message.steps.map((step, stepIdx) => (
                  <div key={stepIdx} className="step">
                    <div className="step-header">
                      <span className="step-number">Step {step.iteration || stepIdx + 1}</span>
                      {step.thought && (
                        <span className="step-thought">{step.thought}</span>
                      )}
                    </div>
                    {step.tool && (
                      <div className="step-tool">
                        <code>{step.tool}</code>
                        {step.args && Object.keys(step.args).length > 0 && (
                          <span className="step-args">
                            {Object.entries(step.args).map(([key, val]) => (
                              <span key={key} className="step-arg">
                                {key}: {typeof val === 'object' ? JSON.stringify(val) : val}
                              </span>
                            ))}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}