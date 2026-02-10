import { useState } from 'react'
import { Upload, FileSpreadsheet, CheckCircle, AlertCircle } from 'lucide-react'
import axios from 'axios'

export default function FileUpload({ onFileUploaded }) {
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(false)

  const handleFileChange = async (e) => {
    const file = e.target.files[0]
    if (!file) return

    // Validate file type
    const allowedTypes = ['text/csv', 'application/vnd.ms-excel', 
                         'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']
    
    if (!allowedTypes.includes(file.type) && !file.name.match(/\.(csv|xlsx|xls)$/i)) {
      setError('Please upload a CSV or Excel file')
      return
    }

    setUploading(true)
    setError(null)
    setSuccess(false)

    const formData = new FormData()
    formData.append('file', file)

    try {
      const response = await axios.post('/api/upload', formData, {
        headers: {
          'Content-Type': 'multipart/form-data'
        }
      })

      setSuccess(true)
      setError(null)
      onFileUploaded(response.data.file_info)
      
      // Reset success message after 3 seconds
      setTimeout(() => setSuccess(false), 3000)
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to upload file')
      setSuccess(false)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="file-upload">
      <h2>Upload Data File</h2>
      
      <label className="upload-button">
        <input
          type="file"
          accept=".csv,.xlsx,.xls"
          onChange={handleFileChange}
          disabled={uploading}
        />
        <div className="upload-content">
          {uploading ? (
            <>
              <Upload className="icon spinning" />
              <span>Uploading...</span>
            </>
          ) : (
            <>
              <FileSpreadsheet className="icon" />
              <span>Choose CSV or Excel file</span>
            </>
          )}
        </div>
      </label>

      {error && (
        <div className="message error">
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      {success && (
        <div className="message success">
          <CheckCircle size={16} />
          File uploaded successfully!
        </div>
      )}
    </div>
  )
}