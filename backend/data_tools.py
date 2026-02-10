import pandas as pd
import json
import numpy as np
from pathlib import Path
from typing import Dict, Any, List
import os
import chardet

class DataProcessor:
    def __init__(self, upload_folder='uploads'):
        self.upload_folder = upload_folder
        self.loaded_data = {}
        os.makedirs(upload_folder, exist_ok=True)
    
    def _detect_encoding(self, filepath: str) -> str:
        """Detect the encoding of a file."""
        with open(filepath, 'rb') as f:
            raw_data = f.read(10000)  # Read first 10KB
            result = chardet.detect(raw_data)
            return result['encoding'] or 'utf-8'
    
    def _serialize_value(self, val):
        """Convert a value to JSON-serializable format."""
        if pd.isna(val):
            return None
        elif isinstance(val, (np.integer, np.int64, np.int32)):
            return int(val)
        elif isinstance(val, (np.floating, np.float64, np.float32)):
            return float(val)
        elif isinstance(val, np.ndarray):
            return val.tolist()
        elif isinstance(val, (set, frozenset)):
            return list(val)
        elif isinstance(val, (pd.Timestamp, pd.Timedelta)):
            return str(val)
        elif isinstance(val, (pd.Series, pd.DataFrame)):
            return val.to_dict()
        elif hasattr(val, 'isoformat'):  # datetime objects
            return val.isoformat()
        else:
            return val
    
    def _clean_dict(self, data):
        """Recursively clean a dictionary to be JSON serializable."""
        if isinstance(data, dict):
            return {k: self._clean_dict(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._clean_dict(item) for item in data]
        else:
            return self._serialize_value(data)
    
    def load_file(self, filepath: str) -> Dict[str, Any]:
        """Load CSV or Excel file with automatic encoding detection."""
        path = Path(filepath)
        
        if not path.exists():
            return {"error": f"File not found: {filepath}"}
        
        try:
            if path.suffix.lower() == '.csv':
                # Try different encodings
                encodings_to_try = []
                
                # First, try to detect the encoding
                detected_encoding = self._detect_encoding(filepath)
                if detected_encoding:
                    encodings_to_try.append(detected_encoding)
                
                # Add common encodings as fallbacks
                encodings_to_try.extend([
                    'utf-8',
                    'latin-1',
                    'iso-8859-1',
                    'cp1252',
                    'utf-16'
                ])
                
                # Remove duplicates while preserving order
                encodings_to_try = list(dict.fromkeys(encodings_to_try))
                
                df = None
                last_error = None
                
                for encoding in encodings_to_try:
                    try:
                        df = pd.read_csv(filepath, encoding=encoding)
                        print(f"Successfully loaded CSV with encoding: {encoding}")
                        break
                    except (UnicodeDecodeError, UnicodeError) as e:
                        last_error = e
                        continue
                    except Exception as e:
                        # Other errors (like parsing errors) - don't continue trying encodings
                        return {"error": f"Error parsing CSV: {str(e)}"}
                
                if df is None:
                    return {
                        "error": f"Could not decode file. Tried encodings: {', '.join(encodings_to_try)}. "
                                f"Last error: {str(last_error)}"
                    }
                
            elif path.suffix.lower() in ['.xlsx', '.xls']:
                # Excel files handle encoding automatically
                df = pd.read_excel(filepath)
            else:
                return {"error": f"Unsupported file type: {path.suffix}"}
            
            # Clean column names (remove extra spaces, special characters)
            df.columns = df.columns.str.strip()
            
            # Store the dataframe with the full path as key
            self.loaded_data[filepath] = df
            
            # Detect and convert date columns
            for col in df.columns:
                if df[col].dtype == 'object':
                    # Try to convert to datetime if it looks like a date
                    if any(keyword in col.lower() for keyword in ['date', 'time', 'day', 'month', 'year']):
                        try:
                            df[col] = pd.to_datetime(df[col], errors='ignore')
                        except:
                            pass
            
            # Get basic info
            preview_rows = min(10, len(df))
            preview_data = df.head(preview_rows).to_dict(orient='records')
            
            # Clean preview data
            preview_data = self._clean_dict(preview_data)
            
            return {
                "success": True,
                "filepath": filepath,
                "filename": path.name,
                "rows": int(len(df)),
                "columns": list(df.columns),
                "preview": preview_data,
                "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()}
            }
        except Exception as e:
            return {"error": f"Failed to load file: {str(e)}"}
    
    def get_summary(self, filepath: str) -> Dict[str, Any]:
        """Get statistical summary of the data."""
        if filepath not in self.loaded_data:
            return {"error": "File not loaded. Load it first."}
        
        df = self.loaded_data[filepath]
        
        summary = {
            "shape": {"rows": int(df.shape[0]), "columns": int(df.shape[1])},
            "columns": list(df.columns),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "missing_values": {col: int(count) for col, count in df.isnull().sum().items()},
            "numeric_summary": {}
        }
        
        # Add numeric summaries
        numeric_cols = df.select_dtypes(include=['number']).columns
        if len(numeric_cols) > 0:
            desc = df[numeric_cols].describe()
            # Convert to serializable format
            summary["numeric_summary"] = self._clean_dict(desc.to_dict())
        
        return summary
    
    def query_data(self, filepath: str, conditions: Dict[str, Any]) -> Dict[str, Any]:
        """Query data based on conditions."""
        if filepath not in self.loaded_data:
            return {"error": "File not loaded."}
        
        df = self.loaded_data[filepath]
        
        try:
            result_df = df.copy()
            
            # Apply filters
            for column, condition in conditions.items():
                if column not in df.columns:
                    continue
                    
                if isinstance(condition, dict):
                    if 'gt' in condition:
                        result_df = result_df[result_df[column] > condition['gt']]
                    if 'lt' in condition:
                        result_df = result_df[result_df[column] < condition['lt']]
                    if 'eq' in condition:
                        result_df = result_df[result_df[column] == condition['eq']]
                else:
                    result_df = result_df[result_df[column] == condition]
            
            # Convert to dict and clean
            data = result_df.head(100).to_dict(orient='records')
            data = self._clean_dict(data)
            
            return {
                "success": True,
                "rows_returned": int(len(result_df)),
                "data": data
            }
        except Exception as e:
            return {"error": f"Query error: {str(e)}"}
    
    def aggregate_data(self, filepath: str, groupby: List[str], 
                      aggregations: Dict[str, str]) -> Dict[str, Any]:
        """Perform groupby aggregation."""
        if filepath not in self.loaded_data:
            return {"error": "File not loaded."}
        
        df = self.loaded_data[filepath]
        
        try:
            result = df.groupby(groupby).agg(aggregations).reset_index()
            
            # Convert to dict and clean
            data = result.to_dict(orient='records')
            data = self._clean_dict(data)
            
            return {
                "success": True,
                "data": data
            }
        except Exception as e:
            return {"error": f"Aggregation error: {str(e)}"}
    
    def get_unique_values(self, filepath: str, column: str) -> Dict[str, Any]:
        """Get unique values from a column."""
        if filepath not in self.loaded_data:
            return {"error": "File not loaded."}
        
        df = self.loaded_data[filepath]
        
        if column not in df.columns:
            return {"error": f"Column '{column}' not found"}
        
        try:
            # Get unique values and convert to list
            unique_vals = df[column].unique()
            
            # Handle NaN values and convert to serializable format
            unique_vals_clean = []
            for v in unique_vals:
                if pd.notna(v):
                    unique_vals_clean.append(self._serialize_value(v))
            
            return {
                "success": True,
                "column": column,
                "unique_values": unique_vals_clean,
                "count": int(len(unique_vals_clean))
            }
        except Exception as e:
            return {"error": str(e)}
    
    def compare_groups(self, filepath: str, groupby: str, metrics: list) -> Dict[str, Any]:
        """Compare multiple metrics across groups."""
        if filepath not in self.loaded_data:
            return {"error": "File not loaded."}
        
        df = self.loaded_data[filepath]
        
        if groupby not in df.columns:
            return {"error": f"Column '{groupby}' not found"}
        
        try:
            # Calculate metrics for each group
            agg_dict = {metric: 'mean' for metric in metrics if metric in df.columns}
            
            if not agg_dict:
                return {"error": f"None of the metrics {metrics} found in columns"}
            
            result = df.groupby(groupby).agg(agg_dict).reset_index()
            
            # Calculate overall averages for comparison
            overall_avgs = {}
            for metric in agg_dict.keys():
                avg_val = df[metric].mean()
                # Convert to float, handling NaN
                if pd.notna(avg_val):
                    overall_avgs[metric] = float(avg_val)
                else:
                    overall_avgs[metric] = 0.0
            
            # Convert result to dict and clean ALL values
            data = []
            for _, row in result.iterrows():
                row_dict = {}
                for col in result.columns:
                    val = row[col]
                    # Serialize each value properly
                    row_dict[col] = self._serialize_value(val)
                data.append(row_dict)
            
            return {
                "success": True,
                "by_group": data,
                "overall_averages": overall_avgs,
                "group_count": int(len(result))
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"error": f"Comparison error: {str(e)}"}