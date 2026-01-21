#!/usr/bin/env python3
"""
Step 2: For each issue - Read code from JSON → Send to SLM → Apply fix
Processes issues ONE BY ONE
"""
import json
import subprocess
import re
from pathlib import Path
from datetime import datetime

def get_code_context(full_code, text_range):
    """Extract exact buggy code section using textRange"""
    if not full_code:
        return None
    
    lines = full_code.split('\n')
    
    # Get exact range from SonarQube
    start_line = text_range.get('startLine', 1)
    end_line = text_range.get('endLine', start_line)
    
    # Add context (5 lines before/after)
    context_start = max(0, start_line - 6)  # -6 because 0-indexed
    context_end = min(len(lines), end_line + 5)
    
    return {
        'context': '\n'.join(lines[context_start:context_end]),
        'buggy_section': '\n'.join(lines[start_line-1:end_line]),
        'start_line': start_line,
        'end_line': end_line
    }

def build_fix_prompt(issue, code_info):
    """Build prompt asking LLM to return FIXED CODE for the exact buggy section"""
    rule_id = issue['rule']
    message = issue['message']
    
    prompt = f"""You are a Java code fixer. Fix ONLY the buggy section and return it.

BUG: {rule_id}
MESSAGE: {message}

CONTEXT (showing surrounding code):
```java
{code_info['context']}
```

BUGGY SECTION (lines {code_info['start_line']}-{code_info['end_line']}):
```java
{code_info['buggy_section']}
```

TASK:
1. Fix ONLY the buggy section above (lines {code_info['start_line']}-{code_info['end_line']})
2. Return the COMPLETE FIXED version of those exact lines
3. Do NOT return the entire context
4. Do NOT add explanations
5. Return ONLY valid Java code
6. Do NOT use markdown code blocks

Return the fixed section now:"""
    
    return prompt

def query_ollama(prompt, model='qwen2.5-coder:7b-instruct', timeout=120):
    """Query Ollama LLM"""
    try:
        result = subprocess.run(
            ['ollama', 'run', model, prompt],
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout
        return None
    except Exception as e:
        print(f"   ❌ Ollama error: {e}")
        return None

def clean_llm_response(response):
    """Clean LLM response to get just the code"""
    # Remove ANSI codes
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    clean = ansi_escape.sub('', response)
    
    # Remove markdown code blocks if present
    if '```' in clean:
        # Extract content between ``` markers
        parts = clean.split('```')
        for i, part in enumerate(parts):
            if i % 2 == 1:  # Odd indices are inside code blocks
                # Remove language identifier (first line)
                lines = part.strip().split('\n')
                if lines and lines[0].strip().lower() in ['java', 'javascript', 'js', '']:
                    code = '\n'.join(lines[1:])
                else:
                    code = '\n'.join(lines)
                return code.strip()
    
    # No code blocks found, return as-is
    return clean.strip()

def validate_and_extract_fix(llm_response, buggy_section, expected_lines):
    """
    Validate LLM response and extract the actual fix.
    If LLM returns too much (whole context), try to extract just the changed part.
    """
    response_lines = llm_response.split('\n')
    num_response_lines = len(response_lines)
    
    # Case 1: Perfect! LLM returned exactly the right number of lines
    if num_response_lines == expected_lines:
        return llm_response, "perfect"
    
    # Case 2: LLM returned too many lines (probably returned context)
    if num_response_lines > expected_lines * 3:
        print(f"   ⚠️  LLM returned {num_response_lines} lines, expected ~{expected_lines}")
        print(f"   🔍 Trying to extract changed lines...")
        
        # Strategy: Find the line with similar structure but key changes
        buggy_stripped = buggy_section.strip()
        
        # Extract key identifiers from buggy code (e.g., variable names, method calls)
        # For "var comments = userComments.getOrDefault(...)"
        # Key parts: "var comments", "userComments", "getOrDefault"
        key_parts = []
        for word in ['var ', 'try ', 'Statement ', 'getOrDefault', 'prepareStatement', 
                     'createStatement', 'return ', 'new ', '=']:
            if word in buggy_stripped:
                key_parts.append(word)
        
        best_match = None
        best_score = 0
        
        for i in range(len(response_lines)):
            potential_fix = '\n'.join(response_lines[i:i+expected_lines])
            potential_stripped = potential_fix.strip()
            
            # Skip if identical
            if potential_stripped == buggy_stripped:
                continue
            
            # Count how many key parts match (similar structure)
            matching_parts = sum(1 for part in key_parts if part in potential_stripped)
            
            # Calculate length similarity
            len_ratio = len(potential_stripped) / max(len(buggy_stripped), 1)
            
            # Good fix: has most key parts, similar length, but IS different
            if matching_parts >= len(key_parts) * 0.6 and 0.7 < len_ratio < 1.3:
                if potential_stripped != buggy_stripped:
                    score = matching_parts * 100 + (1.0 - abs(1.0 - len_ratio)) * 10
                    if score > best_score:
                        best_score = score
                        best_match = potential_fix
        
        if best_match:
            print(f"   ✅ Extracted likely fix (score: {best_score:.1f})")
            return best_match, "extracted"
        
        # Fallback: if extraction failed, maybe LLM is being too verbose
        # Just return the whole thing and let it fail gracefully
        print(f"   ⚠️  Using full LLM response (may cause issues)")
        return llm_response, "unvalidated"
    
    # Case 3: Slightly different length (maybe LLM added/removed whitespace)
    if abs(num_response_lines - expected_lines) <= 2:
        print(f"   ⚠️  LLM returned {num_response_lines} lines, expected {expected_lines} (close enough)")
        return llm_response, "acceptable"
    
    # Case 4: Too short or something unexpected
    print(f"   ❌ Unexpected response length: {num_response_lines} lines")
    return None, "invalid"

def replace_code_in_file(filepath, start_line, end_line, new_code):
    """Replace code in file between start_line and end_line (inclusive)"""
    repo_path = Path('/Volumes/haireach/WebGoat')
    full_path = repo_path / filepath
    
    try:
        with open(full_path, 'r') as f:
            lines = f.readlines()
        
        # Split new_code into lines (preserve the indentation)
        new_code_lines = new_code.split('\n')
        # Ensure each line ends with newline
        new_code_lines = [line + '\n' for line in new_code_lines]
        
        # Replace: keep before, insert new, keep after
        # Lines are 1-indexed in SonarQube, but 0-indexed in Python
        new_lines = (
            lines[:start_line-1] +      # Everything before bug
            new_code_lines +             # Fixed code
            lines[end_line:]             # Everything after bug
        )
        
        with open(full_path, 'w') as f:
            f.writelines(new_lines)
        
        return True
    except Exception as e:
        print(f"   ❌ Error writing file: {e}")
        return False

def fix_issues(issues_file='sonar_issues.json', config_file='config.json'):
    """Fix all issues ONE BY ONE using code from JSON"""
    
    # Load issues (now with code!)
    with open(issues_file) as f:
        issues = json.load(f)
    
    # Load config
    with open(config_file) as f:
        config = json.load(f)
    
    ollama_config = config['ollama']
    processing = config['processing']
    
    print(f"\n🚀 Processing {len(issues)} issues ONE BY ONE\n")
    print(f"   Reading code from: {issues_file}")
    print(f"   Using model: {ollama_config['model']}\n")
    
    results = []
    fixed = 0
    failed = 0
    
    for index, issue in enumerate(issues, 1):
        rule_id = issue['rule']
        component = issue['component']
        filepath = component.replace('Webgoat:', '')
        line = issue.get('line', 1)
        message = issue['message']
        
        print(f"{'='*80}")
        print(f"🔧 Issue {index}/{len(issues)}: {rule_id}")
        print(f"   File: {filepath}:{line}")
        print(f"   Message: {message[:60]}...")
        print(f"{'='*80}")
        
        result = {
            'index': index,
            'rule': rule_id,
            'file': filepath,
            'line': line,
            'message': message,
            'status': 'pending',
            'timestamp': datetime.now().isoformat(),
            'slm_interaction': {}
        }
        
        # Get code from JSON (already fetched in step1!)
        full_code = issue.get('full_code')
        
        if not full_code:
            print(f"   ❌ No code in JSON (run step1 again?)")
            result['status'] = 'failed'
            result['error'] = 'No code in JSON'
            results.append(result)
            failed += 1
            continue
        
        print(f"   ✅ Got code from JSON ({len(full_code.split(chr(10)))} lines)")
        
        # Get exact buggy section using textRange
        text_range = issue.get('textRange', {})
        if not text_range:
            # Fallback to line number
            text_range = {'startLine': line, 'endLine': line}
        
        code_info = get_code_context(full_code, text_range)
        
        if not code_info:
            print(f"   ❌ Could not extract code context")
            result['status'] = 'failed'
            result['error'] = 'No code context'
            results.append(result)
            failed += 1
            continue
        
        print(f"   📍 Buggy section: lines {code_info['start_line']}-{code_info['end_line']}")
        
        # Build prompt
        print(f"   📝 Building prompt for SLM...")
        prompt = build_fix_prompt(issue, code_info)
        
        # Save prompt to result
        result['slm_interaction']['prompt'] = prompt
        result['slm_interaction']['buggy_code'] = code_info['buggy_section']
        result['slm_interaction']['context'] = code_info['context']
        
        # Query SLM
        print(f"   🤖 Querying SLM...")
        response = query_ollama(prompt, ollama_config['model'], ollama_config['timeout'])
        
        # Save raw response
        result['slm_interaction']['raw_response'] = response if response else None
        
        if not response:
            print(f"   ❌ No SLM response")
            result['status'] = 'failed'
            result['error'] = 'No SLM response'
            results.append(result)
            failed += 1
            continue
        
        # Clean response
        fixed_code = clean_llm_response(response)
        
        # Save cleaned response
        result['slm_interaction']['cleaned_response'] = fixed_code
        
        print(f"   📄 SLM returned {len(fixed_code)} chars")
        print(f"   Preview: {fixed_code[:100]}")
        
        # Validate and extract the actual fix
        expected_lines = code_info['end_line'] - code_info['start_line'] + 1
        validated_fix, status = validate_and_extract_fix(
            fixed_code, 
            code_info['buggy_section'], 
            expected_lines
        )
        
        # Save validation result
        result['slm_interaction']['validated_fix'] = validated_fix
        result['slm_interaction']['validation_status'] = status
        
        if validated_fix is None:
            print(f"   ❌ Could not validate LLM response (status: {status})")
            result['status'] = 'failed'
            result['error'] = f'Invalid LLM response: {status}'
            results.append(result)
            failed += 1
            continue
        
        if status != 'perfect':
            print(f"   ⚠️  Using {status} match")
        
        # Apply fix to file
        print(f"   💾 Replacing lines {code_info['start_line']}-{code_info['end_line']}...")
        success = replace_code_in_file(
            filepath, 
            code_info['start_line'], 
            code_info['end_line'], 
            validated_fix
        )
        
        if success:
            print(f"   ✅ Fix applied!")
            result['status'] = 'fixed'
            result['slm_interaction']['applied'] = True
            fixed += 1
        else:
            print(f"   ❌ Failed to write file")
            result['status'] = 'failed'
            result['error'] = 'Failed to write file'
            result['slm_interaction']['applied'] = False
            failed += 1
        
        results.append(result)
        
        # Delay before next
        if index < len(issues):
            import time
            delay = processing.get('delay_between_requests', 2)
            print(f"   ⏳ Waiting {delay}s...\n")
            time.sleep(delay)
    
    # Save detailed log
    log_file = 'fix_results.json'
    with open(log_file, 'w') as f:
        json.dump({
            'timestamp': datetime.now().isoformat(),
            'total': len(issues),
            'fixed': fixed,
            'failed': failed,
            'success_rate': f"{(fixed/len(issues)*100):.1f}%",
            'results': results
        }, f, indent=2)
    
    print(f"\n{'='*80}")
    print(f"✨ COMPLETE!")
    print(f"{'='*80}")
    print(f"✅ Fixed: {fixed}/{len(issues)}")
    print(f"❌ Failed: {failed}/{len(issues)}")
    print(f"📊 Success Rate: {(fixed/len(issues)*100):.1f}%")
    print(f"💾 Log: {log_file}")
    print(f"{'='*80}\n")

if __name__ == '__main__':
    fix_issues()
