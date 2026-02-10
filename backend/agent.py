import ollama
import json
import re
import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional
from data_tools import DataProcessor

class DataAgent:
    """Generalized agent that adapts to any dataset."""
    
    def __init__(self, model_name: str = "llama3.2"):
        self.model_name = model_name
        self.data_processor = DataProcessor()
    
    def _clean_for_json(self, obj):
        """Recursively clean objects to be JSON serializable."""
        if isinstance(obj, dict):
            return {k: self._clean_for_json(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._clean_for_json(item) for item in obj]
        elif isinstance(obj, (pd.Timestamp, pd.Timedelta)):
            return str(obj)
        elif isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)):
            return int(obj)
        elif isinstance(obj, (np.floating, np.float64, np.float32, np.float16)):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, (set, frozenset)):
            return list(obj)
        elif pd.isna(obj):
            return None
        elif hasattr(obj, 'isoformat'):  # datetime objects
            return obj.isoformat()
        else:
            return obj
    
    def process_message(self, user_message: str) -> Dict[str, Any]:
        """Process message with adaptive analysis."""
        
        # Load file if needed
        loaded_files = list(self.data_processor.loaded_data.keys())
        if not loaded_files:
            import os
            from pathlib import Path
            upload_dir = Path("uploads")
            
            if upload_dir.exists():
                files = list(upload_dir.glob("*.csv")) + list(upload_dir.glob("*.xlsx"))
                if files:
                    first_file = str(files[0])
                    self.data_processor.load_file(first_file)
                    loaded_files = [first_file]
        
        if not loaded_files:
            return {
                "success": False,
                "answer": "No data file loaded. Please upload a file first.",
                "steps": []
            }
        
        filepath = loaded_files[0]
        query_lower = user_message.lower()
        
        # FAST PATH: Simple queries that work for any dataset
        simple_result = self._try_simple_patterns(user_message, query_lower, filepath)
        if simple_result:
            return self._clean_for_json(simple_result)
        
        # ADAPTIVE PATH: Use LLM to understand the data and query
        result = self._adaptive_analysis(user_message, filepath)
        return self._clean_for_json(result)
    
    def _try_simple_patterns(self, query: str, query_lower: str, filepath: str) -> Optional[Dict[str, Any]]:
        """Handle simple queries that work for any dataset."""
        
        df = self.data_processor.loaded_data[filepath]
        steps = []
        
        # 1. Column info (universal)
        if any(word in query_lower for word in ['column', 'field', 'what data', "what's in", 'structure', 'variables']):
            columns = list(df.columns)
            dtypes = {col: str(dtype) for col, dtype in df.dtypes.items()}
            
            steps.append({
                "iteration": 1,
                "thought": "Showing dataset structure",
                "tool": "list_columns",
                "args": {"filepath": filepath}
            })
            
            answer = f"**Dataset Structure** ({len(df)} rows × {len(columns)} columns):\n\n"
            for col in columns:
                answer += f"• **{col}** — {dtypes[col]}\n"
            
            return {"success": True, "answer": answer, "steps": steps}
        
        # 2. Summary (universal)
        if any(word in query_lower for word in ['summary', 'describe', 'overview', 'info', 'statistics']):
            steps.append({
                "iteration": 1,
                "thought": "Generating statistical summary",
                "tool": "get_summary",
                "args": {"filepath": filepath}
            })
            
            summary = self.data_processor.get_summary(filepath)
            
            answer = f"**Dataset Summary:**\n\n"
            answer += f"📊 **Size:** {summary['shape']['rows']} rows × {summary['shape']['columns']} columns\n\n"
            
            if summary.get('numeric_summary'):
                answer += f"**Numeric Columns:**\n"
                for col, stats in summary['numeric_summary'].items():
                    if col == 'count':
                        continue
                    mean_val = stats.get('mean', 0)
                    min_val = stats.get('min', 0)
                    max_val = stats.get('max', 0)
                    answer += f"\n• **{col}:**\n"
                    answer += f"  - Mean: {mean_val:.2f}\n"
                    answer += f"  - Range: {min_val:.2f} to {max_val:.2f}\n"
            
            return {"success": True, "answer": answer, "steps": steps}
        
        # 3. Simple average (only if clearly simple - no filters/conditions)
        if self._is_simple_average_query(query_lower) and 'by' in query_lower:
            return self._handle_simple_average(query, query_lower, filepath, df, steps)
        
        return None
    
    def _is_simple_average_query(self, query_lower: str) -> bool:
        """Check if it's a simple average with no complexity."""
        has_average = any(word in query_lower for word in ['average', 'mean'])
        
        # Any complexity indicators?
        has_complexity = any(word in query_lower for word in [
            'where', 'with', 'for', 'when', 'if', 'only',
            'high', 'low', 'above', 'below', 'greater', 'less',
            'but', 'however', 'which', 'compare', 'versus'
        ])
        
        return has_average and not has_complexity
    
    def _handle_simple_average(self, query: str, query_lower: str, filepath: str, df, steps: List) -> Optional[Dict[str, Any]]:
        """Handle simple average queries."""
        
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
        
        if not numeric_cols or not categorical_cols:
            return None
        
        # Find columns mentioned in query
        value_col = None
        group_col = None
        
        # Look for "by X" pattern
        by_match = re.search(r'by\s+(\w+)', query_lower)
        if by_match:
            potential_col = by_match.group(1)
            for col in df.columns:
                if col.lower() == potential_col or potential_col in col.lower().replace(' ', ''):
                    if col in categorical_cols:
                        group_col = col
                    break
        
        # Find numeric column mentioned
        for col in numeric_cols:
            if col.lower() in query_lower or col.lower().replace(' ', '') in query_lower.replace(' ', ''):
                value_col = col
                break
        
        # Defaults
        if not value_col:
            value_col = numeric_cols[0]
        if not group_col:
            group_col = categorical_cols[0] if categorical_cols else None
        
        if not group_col:
            return None
        
        steps.append({
            "iteration": 1,
            "thought": f"Calculating average {value_col} grouped by {group_col}",
            "tool": "aggregate_data",
            "args": {"groupby": [group_col], "column": value_col, "operation": "mean"}
        })
        
        result = self.data_processor.aggregate_data(
            filepath,
            groupby=[group_col],
            aggregations={value_col: 'mean'}
        )
        
        if "error" in result:
            return None
        
        answer = f"**Average {value_col} by {group_col}:**\n\n"
        for row in sorted(result['data'], key=lambda x: x.get(value_col, 0), reverse=True):
            answer += f"• **{row[group_col]}:** {row[value_col]:.2f}\n"
        
        return {"success": True, "answer": answer, "steps": steps}
    
    def _adaptive_analysis(self, user_message: str, filepath: str) -> Dict[str, Any]:
        """Use LLM to adaptively analyze any dataset."""
        
        df = self.data_processor.loaded_data[filepath]
        
        print(f"\n{'='*60}")
        print(f"Adaptive Analysis")
        print(f"{'='*60}")
        
        # Build dataset profile
        dataset_profile = self._build_dataset_profile(df)
        
        print(f"Dataset profile:\n{json.dumps(dataset_profile, indent=2)}")
        
        steps = []
        
        try:
            # Ask LLM to analyze the query in context of THIS dataset
            prompt = self._create_adaptive_prompt(dataset_profile, user_message)
            
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "You are a data analysis expert. Analyze questions about datasets and describe what operations are needed."},
                    {"role": "user", "content": prompt}
                ],
                options={"temperature": 0.2, "num_predict": 300}
            )
            
            analysis = response['message']['content']
            print(f"\nLLM Analysis:\n{analysis}\n")
            
            # Execute based on analysis
            result = self._execute_adaptive(analysis, user_message, filepath, df, dataset_profile)
            
            if result:
                steps.append({
                    "iteration": 1,
                    "thought": analysis,
                    "tool": "adaptive_analysis",
                    "args": {"question": user_message}
                })
                return {"success": True, "answer": result, "steps": steps}
        
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()
        
        # Fallback
        return {
            "success": False,
            "answer": f"I'm having trouble analyzing that question. Here's what I know about your data:\n\n{self._describe_dataset(df)}\n\nCould you rephrase your question?",
            "steps": steps
        }
    
    def _build_dataset_profile(self, df) -> Dict[str, Any]:
        """Build a profile of the dataset to understand what it contains."""
        
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
        date_cols = df.select_dtypes(include=['datetime64']).columns.tolist()
        
        # Infer possible date columns that are stored as strings
        for col in categorical_cols[:]:
            if any(keyword in col.lower() for keyword in ['date', 'time', 'day', 'month', 'year']):
                try:
                    pd.to_datetime(df[col].head(10))
                    date_cols.append(col)
                    categorical_cols.remove(col)
                except:
                    pass
        
        # Sample values for context - CLEAN THEM!
        samples = {}
        for col in list(df.columns)[:10]:  # Limit to first 10 columns
            raw_samples = df[col].dropna().head(3).tolist()
            # Clean each sample value
            samples[col] = [self._clean_for_json(val) for val in raw_samples]
        
        return {
            "columns": list(df.columns),
            "numeric_columns": numeric_cols,
            "categorical_columns": categorical_cols,
            "date_columns": date_cols,
            "row_count": len(df),
            "samples": samples
        }
    
    def _create_adaptive_prompt(self, profile: Dict, question: str) -> str:
        """Create a prompt that helps LLM understand THIS specific dataset."""
        
        return f"""Analyze this question about a dataset:

**Dataset Profile:**
- Total rows: {profile['row_count']}
- Numeric columns: {', '.join(profile['numeric_columns'][:10])}
- Categorical columns: {', '.join(profile['categorical_columns'][:10])}
- Date columns: {', '.join(profile['date_columns'][:5])}

**Sample data:**
{json.dumps(profile['samples'], indent=2, default=str)[:800]}

**User's Question:** {question}

**Your task:** Describe what analysis is needed in 2-3 sentences:
1. What filtering/conditions are needed?
2. What columns should be analyzed?
3. What type of calculation (average, count, comparison, etc.)?

Be specific about column names from the dataset above."""
    
    def _execute_adaptive(self, analysis: str, question: str, filepath: str, df, profile: Dict) -> Optional[str]:
        """Execute analysis adaptively based on dataset and question."""
        
        analysis_lower = analysis.lower()
        question_lower = question.lower()
        
        numeric_cols = profile['numeric_columns']
        categorical_cols = profile['categorical_columns']
        date_cols = profile['date_columns']
        
        print(f"\nExecuting adaptive analysis...")
        print(f"Question keywords: {question_lower[:100]}")
        
        # Find columns mentioned in question OR analysis
        mentioned_cols = []
        all_text = (question_lower + ' ' + analysis_lower).replace('-', ' ').replace('_', ' ')
        
        for col in df.columns:
            col_clean = col.lower().replace('-', ' ').replace('_', ' ')
            if col_clean in all_text or col.lower() in all_text:
                mentioned_cols.append(col)
        
        print(f"Mentioned columns: {mentioned_cols}")
        
        try:
            # PATTERN 1: Comparison/correlation between two metrics
            if any(word in analysis_lower for word in ['compare', 'high', 'low', 'both', 'correlation', 'relationship']):
                print("\nPattern: Comparison")
                
                # Find 2+ numeric columns
                numeric_mentioned = [c for c in mentioned_cols if c in numeric_cols]
                
                if len(numeric_mentioned) < 2:
                    # Infer from all numeric columns
                    numeric_mentioned = numeric_cols[:2]
                
                if len(numeric_mentioned) >= 2:
                    groupby_col = next((c for c in mentioned_cols if c in categorical_cols), 
                                     categorical_cols[0] if categorical_cols else None)
                    
                    if groupby_col:
                        print(f"Comparing {numeric_mentioned[:2]} by {groupby_col}")
                        
                        result = self.data_processor.compare_groups(filepath, groupby_col, numeric_mentioned[:2])
                        
                        if result.get("success"):
                            metrics = numeric_mentioned[:2]
                            answer = f"**Analysis of {' and '.join(metrics)} by {groupby_col}:**\n\n"
                            
                            overall = result['overall_averages']
                            
                            # Check if question asks about specific pattern (high/low)
                            looking_for_high_low = 'high' in question_lower and 'low' in question_lower
                            
                            if looking_for_high_low:
                                interesting = []
                                for row in result['by_group']:
                                    high_first = row.get(metrics[0], 0) > overall.get(metrics[0], 0)
                                    low_second = row.get(metrics[1], 0) < overall.get(metrics[1], 0)
                                    
                                    if high_first and low_second:
                                        interesting.append(self._clean_for_json(row))
                                
                                if interesting:
                                    answer += f"**Groups with high {metrics[0]} but low {metrics[1]}:**\n\n"
                                    for row in interesting:
                                        group_val = self._clean_for_json(row[groupby_col])
                                        answer += f"• **{group_val}:**\n"
                                        answer += f"  - {metrics[0]}: {row[metrics[0]]:.2f} (avg: {overall[metrics[0]]:.2f})\n"
                                        answer += f"  - {metrics[1]}: {row[metrics[1]]:.2f} (avg: {overall[metrics[1]]:.2f})\n\n"
                                else:
                                    answer += "No groups found matching that pattern.\n\n"
                            
                            # Show all groups
                            answer += f"**All {groupby_col} groups:**\n\n"
                            for row in result['by_group']:
                                row_clean = self._clean_for_json(row)
                                group_val = row_clean[groupby_col]
                                answer += f"• **{group_val}:**\n"
                                for metric in metrics:
                                    val = row_clean.get(metric, 0)
                                    avg = overall.get(metric, 0)
                                    answer += f"  - {metric}: {val:.2f}\n"
                                answer += "\n"
                            
                            return answer
            
            # PATTERN 2: Filter then aggregate
            if any(word in analysis_lower for word in ['filter', 'where', 'only', 'specific', 'when']):
                print("\nPattern: Filter + Aggregate")
                
                # Look for filter conditions
                filter_applied = False
                filtered_df = df.copy()
                filter_description = ""
                
                # Check for date-based filters (e.g., "same day", "within X days")
                if len(date_cols) >= 2 and any(word in question_lower for word in ['same', 'equal', 'match']):
                    print(f"Attempting date comparison with columns: {date_cols}")
                    
                    # Convert to datetime
                    for col in date_cols[:2]:
                        if filtered_df[col].dtype != 'datetime64[ns]':
                            filtered_df[col] = pd.to_datetime(filtered_df[col], errors='coerce')
                    
                    # Compare dates
                    filtered_df = filtered_df[filtered_df[date_cols[0]].dt.date == filtered_df[date_cols[1]].dt.date]
                    filter_applied = True
                    filter_description = f"where {date_cols[0]} = {date_cols[1]}"
                    print(f"Filtered to {len(filtered_df)} rows with matching dates")
                
                # Check for categorical filters
                if not filter_applied:
                    for col in categorical_cols:
                        unique_vals = df[col].unique()[:20]  # Limit check
                        for val in unique_vals:
                            if str(val).lower() in question_lower:
                                filtered_df = filtered_df[filtered_df[col] == val]
                                filter_applied = True
                                filter_description = f"where {col} = {val}"
                                print(f"Filtered to {len(filtered_df)} rows where {col}={val}")
                                break
                        if filter_applied:
                            break
                
                # Now aggregate the filtered data
                value_col = next((c for c in mentioned_cols if c in numeric_cols), 
                               numeric_cols[0] if numeric_cols else None)
                groupby_col = next((c for c in mentioned_cols if c in categorical_cols), 
                                 categorical_cols[0] if categorical_cols else None)
                
                print(f"Aggregating: {value_col} by {groupby_col}")
                
                if value_col and groupby_col and groupby_col in filtered_df.columns:
                    result = filtered_df.groupby(groupby_col).agg({value_col: 'mean'}).reset_index()
                    
                    answer = f"**Average {value_col} {filter_description} by {groupby_col}:**\n\n"
                    if filter_applied:
                        answer += f"*(Based on {len(filtered_df)} filtered rows)*\n\n"
                    
                    for idx in range(len(result)):
                        row_data = {}
                        for col in result.columns:
                            row_data[col] = self._clean_for_json(result.iloc[idx][col])
                        answer += f"• **{row_data[groupby_col]}:** {row_data[value_col]:.2f}\n"
                    
                    return answer
                
                elif value_col:
                    avg = float(filtered_df[value_col].mean())
                    answer = f"**Average {value_col} {filter_description}:** {avg:.2f}\n\n"
                    if filter_applied:
                        answer += f"*(Based on {len(filtered_df)} rows)*"
                    return answer
            
            # PATTERN 3: Simple aggregation
            print("\nPattern: Simple Aggregation")
            
            # Detect operation type
            operation = 'mean'
            if any(word in question_lower for word in ['count', 'how many', 'number of']):
                operation = 'count'
            elif any(word in question_lower for word in ['sum', 'total']):
                operation = 'sum'
            elif any(word in question_lower for word in ['max', 'maximum', 'highest']):
                operation = 'max'
            elif any(word in question_lower for word in ['min', 'minimum', 'lowest']):
                operation = 'min'
            
            value_col = next((c for c in mentioned_cols if c in numeric_cols), 
                           numeric_cols[0] if numeric_cols else None)
            groupby_col = next((c for c in mentioned_cols if c in categorical_cols), 
                             categorical_cols[0] if categorical_cols else None)
            
            print(f"Operation: {operation}, Value: {value_col}, Group: {groupby_col}")
            
            if value_col and groupby_col:
                result = self.data_processor.aggregate_data(
                    filepath,
                    groupby=[groupby_col],
                    aggregations={value_col: operation}
                )
                
                if result.get("success"):
                    op_name = {'mean': 'Average', 'sum': 'Total', 'count': 'Count', 'max': 'Maximum', 'min': 'Minimum'}.get(operation, operation)
                    answer = f"**{op_name} {value_col} by {groupby_col}:**\n\n"
                    
                    # Clean data before sorting
                    cleaned_data = [self._clean_for_json(row) for row in result['data']]
                    
                    for row in sorted(cleaned_data, key=lambda x: x.get(value_col, 0), reverse=True):
                        group_val = row[groupby_col]
                        metric_val = row[value_col]
                        answer += f"• **{group_val}:** {metric_val:.2f}\n"
                    
                    return answer
        
        except Exception as e:
            print(f"Execution error: {e}")
            import traceback
            traceback.print_exc()
        
        return None
    
    def _describe_dataset(self, df) -> str:
        """Generate a helpful description of the dataset."""
        
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
        
        desc = f"**Your dataset has {len(df)} rows and {len(df.columns)} columns:**\n\n"
        
        if numeric_cols:
            desc += f"**Numeric data:** {', '.join(numeric_cols[:5])}\n"
        if categorical_cols:
            desc += f"**Categories:** {', '.join(categorical_cols[:5])}\n"
        
        desc += f"\n**Example questions:**\n"
        if numeric_cols and categorical_cols:
            desc += f"• What's the average {numeric_cols[0]} by {categorical_cols[0]}?\n"
            desc += f"• Show me the total {numeric_cols[0]} for each {categorical_cols[0]}\n"
        if len(numeric_cols) >= 2 and categorical_cols:
            desc += f"• Compare {numeric_cols[0]} and {numeric_cols[1]} across {categorical_cols[0]}\n"
        
        return desc