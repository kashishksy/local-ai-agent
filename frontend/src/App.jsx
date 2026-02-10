import { useState } from 'react'
import FileUpload from './components/FileUpload'
import ChatInterface from './components/ChatInterface'
import './App.css'

function App() {
  const [currentFile, setCurrentFile] = useState(null)
  const [fileInfo, setFileInfo] = useState(null)

  const handleFileUploaded = (info) => {
    setFileInfo(info)
    setCurrentFile(info.filename)
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>🤖 Local AI Data Agent</h1>
        <p>Your private data analysis assistant</p>
      </header>

      <div className="app-container">
        <aside className="sidebar">
          <FileUpload onFileUploaded={handleFileUploaded} />
          
          {fileInfo && (
            <div className="file-info">
              <h3>Current File</h3>
              <p><strong>{fileInfo.filename}</strong></p>
              <p>{fileInfo.rows} rows × {fileInfo.columns.length} columns</p>
              
              <details>
                <summary>Columns</summary>
                <ul>
                  {fileInfo.columns.map((col, idx) => (
                    <li key={idx}>{col}</li>
                  ))}
                </ul>
              </details>
            </div>
          )}
        </aside>

        <main className="main-content">
          <ChatInterface currentFile={currentFile} />
        </main>
      </div>
    </div>
  )
}

export default App