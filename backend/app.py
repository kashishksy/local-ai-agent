from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import json
import numpy as np
import pandas as pd
from werkzeug.utils import secure_filename
from agent import DataAgent
from pathlib import Path

app = Flask(__name__)
CORS(app)  # Enable CORS for React frontend

# Configuration
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls'}
MAX_FILE_SIZE = 16 * 1024 * 1024  # 16MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Initialize agent
agent = DataAgent()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def serialize_for_json(obj):
    """Recursively convert objects to JSON-serializable format."""
    if isinstance(obj, dict):
        return {k: serialize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_for_json(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(serialize_for_json(item) for item in obj)
    elif isinstance(obj, (set, frozenset)):
        return list(obj)
    elif isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float64, np.float32, np.float16)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    elif isinstance(obj, pd.Series):
        return obj.to_dict()
    elif isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient='records')
    elif pd.isna(obj):
        return None
    else:
        return obj

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({"status": "healthy"})

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Upload and process a file."""
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    
    if not allowed_file(file.filename):
        return jsonify({"error": "Invalid file type. Only CSV and Excel files allowed."}), 400
    
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Load the file using the agent's data processor
        result = agent.data_processor.load_file(filepath)
        
        if "error" in result:
            return jsonify(result), 400
        
        # Serialize the response
        response = {
            "success": True,
            "message": "File uploaded successfully",
            "file_info": serialize_for_json(result)
        }
        
        return jsonify(response)
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """Process a chat message."""
    data = request.json
    
    if not data or 'message' not in data:
        return jsonify({"error": "No message provided"}), 400
    
    user_message = data['message']
    
    try:
        response = agent.process_message(user_message)
        
        # Serialize the entire response to ensure JSON compatibility
        serialized_response = serialize_for_json(response)
        
        return jsonify(serialized_response)
    
    except Exception as e:
        import traceback
        traceback.print_exc()  # Print full error to console for debugging
        return jsonify({
            "success": False,
            "error": f"Error processing message: {str(e)}"
        }), 500

@app.route('/api/files', methods=['GET'])
def list_files():
    """List uploaded files."""
    try:
        files = []
        upload_path = Path(app.config['UPLOAD_FOLDER'])
        
        for file_path in upload_path.glob('*'):
            if file_path.is_file() and allowed_file(file_path.name):
                files.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "size": file_path.stat().st_size
                })
        
        return jsonify({"files": files})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    print("Starting Local AI Data Agent Server...")
    print("Backend running on http://localhost:5000")
    print("\nMake sure Ollama is running: ollama serve")
    print("Model loaded: llama3.2")
    app.run(debug=True, port=5000)