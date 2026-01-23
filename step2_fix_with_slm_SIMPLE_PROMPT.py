#!/usr/bin/env python3
"""
SIMPLE PROMPT VERSION: Match the SFT training format

This version uses the EXACT prompt format the SFT model was trained on:
"Fix the buggy Java code:\n{buggy_code}"

This should make the SFT model perform BETTER than the base model!
"""
import json
import re
import sys
from pathlib import Path
from datetime import datetime
import requests
import time

def extract_method_from_code(full_code, bug_line):
    """
    Extract the entire method containing the bug.
    Returns the method code and its start/end line numbers.
    """
    if not full_code:
        return None
    
    lines = full_code.split('\n')
    total_lines = len(lines)
    
    # Find method start by looking backwards for method signature
    method_start = None
    for i in range(bug_line - 1, max(0, bug_line - 100), -1):
        line = lines[i].strip()
        # Look for method signature keywords
        if any(keyword in line for keyword in ['public ', 'private ', 'protected ']):
            # Check if it looks like a method (has parentheses)
            if '(' in line:
                method_start = i
                break
    
    # If no method found, use a block of ~30 lines around the bug
    if method_start is None:
        method_start = max(0, bug_line - 15)
    
    # Find method end by counting braces
    method_end = None
    brace_count = 0
    started_counting = False
    
    for i in range(method_start, min(total_lines, method_start + 200)):
        line = lines[i]
        
        # Start counting after we see the first opening brace
        if '{' in line:
            started_counting = True
        
        if started_counting:
            brace_count += line.count('{') - line.count('}')
            
            # When braces balance, we've found the end
            if brace_count == 0:
                method_end = i
                break
    
    # If no end found, use a block of ~30 lines
    if method_end is None:
        method_end = min(total_lines - 1, bug_line + 15)
    
    return {
        'code_block': '\n'.join(lines[method_start:method_end + 1]),
        'start_line': method_start + 1,  # Convert to 1-indexed
        'end_line': method_end + 1,
        'num_lines': method_end - method_start + 1
    }

def build_simple_prompt(code_block):
    """Build SIMPLE prompt matching SFT training format"""
    prompt = f"""Fix the buggy Java code:
{code_block}

Return ONLY the fixed code block above. Do not include imports, class declarations, or any extra code. Return ONLY the fixed version of the code block shown above."""

    return prompt

def query_ollama_model(prompt, model_name, timeout=120):
    """Query Ollama model"""
    try:
        response = requests.post(
            'http://localhost:11434/api/generate',
            json={
                'model': model_name,
                'prompt': prompt,
                'stream': False,
                'options': {
                    'temperature': 0.7,
                    'top_p': 0.9,
                    'top_k': 40
                }
            },
            timeout=timeout
        )
        
        if response.status_code == 200:
            result = response.json()
            return result.get('response', '')
        else:
            print(f"   ❌ Ollama error: {response.status_code}")
            return None
            
    except Exception as e:
        print(f"   ❌ Error querying Ollama: {e}")
        return None

def clean_llm_response(response):
    """Clean LLM response to get just the code"""
    # Remove ANSI codes
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    clean = ansi_escape.sub('', response)

    # Remove markdown code blocks if present
    if '```' in clean:
        parts = clean.split('```')
        for i, part in enumerate(parts):
            if i % 2 == 1:  # Inside code block
                lines = part.strip().split('\n')
                # Remove language identifier
                if lines and lines[0].strip().lower() in ['java', 'javascript', 'js', '']:
                    return '\n'.join(lines[1:]).strip()
                return '\n'.join(lines).strip()

    return clean.strip()

def validate_java_syntax(code):
    """Basic validation: check for balanced braces"""
    open_braces = code.count('{')
    close_braces = code.count('}')

    if open_braces != close_braces:
        return False, f"Unbalanced braces: {open_braces} {{ vs {close_braces} }}"

    # Check for basic Java syntax issues
    if code.strip().endswith(';'):
        return False, "Code block should not end with semicolon (should be a method/block)"

    return True, "OK"

def replace_code_block_in_file(filepath, start_line, end_line, new_code):
    """Replace code block in file"""
    repo_path = Path('/Volumes/haireach/WebGoat')
    full_path = repo_path / filepath

    try:
        with open(full_path, 'r') as f:
            lines = f.readlines()

        # Split new code into lines
        new_code_lines = [line + '\n' for line in new_code.split('\n')]

        # Replace the block
        new_lines = (
            lines[:start_line-1] +      # Everything before
            new_code_lines +             # Fixed code
            lines[end_line:]             # Everything after
        )

        with open(full_path, 'w') as f:
            f.writelines(new_lines)

        return True
    except Exception as e:
        print(f"   ❌ Error writing file: {e}")
        return False

def fix_issues_simple_prompt(issues_file='sonar_issues.json', config_file='config.json'):
    """Fix all issues using SIMPLE prompt (matching SFT training format)"""

    # Load config
    with open(config_file) as f:
        config = json.load(f)

    model_name = config['ollama']['model_name']
    timeout = config['ollama'].get('timeout', 120)

    # Load issues
    with open(issues_file) as f:
        issues = json.load(f)

    print(f"\n{'='*80}")
    print(f"🚀 SIMPLE PROMPT SLM Bug Fixer")
    print(f"{'='*80}")
    print(f"Model: {model_name}")
    print(f"Prompt Format: SIMPLE (matching SFT training)")
    print(f"Total issues: {len(issues)}")
    print(f"{'='*80}\n")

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

        # Get full code from JSON
        full_code = issue.get('full_code')
        if not full_code:
            print(f"   ❌ No code in JSON")
            result['status'] = 'failed'
            result['error'] = 'No code in JSON'
            results.append(result)
            failed += 1
            continue

        # Extract method/block containing the bug
        print(f"   📦 Extracting code block around line {line}...")
        code_block_info = extract_method_from_code(full_code, line)

        if not code_block_info:
            print(f"   ❌ Could not extract code block")
            result['status'] = 'failed'
            result['error'] = 'Could not extract code block'
            results.append(result)
            failed += 1
            continue

        print(f"   📍 Extracted lines {code_block_info['start_line']}-{code_block_info['end_line']} ({code_block_info['num_lines']} lines)")

        # Build SIMPLE prompt (matching SFT training format)
        print(f"   📝 Building SIMPLE prompt...")
        prompt = build_simple_prompt(code_block_info['code_block'])
        result['slm_interaction']['prompt'] = prompt
        result['slm_interaction']['original_code'] = code_block_info['code_block']

        # Query SLM
        print(f"   🤖 Querying {model_name}...")
        response = query_ollama_model(prompt, model_name, timeout)

        if not response:
            print(f"   ❌ No SLM response")
            result['status'] = 'failed'
            result['error'] = 'No SLM response'
            result['slm_interaction']['raw_response'] = None
            results.append(result)
            failed += 1
            continue

        result['slm_interaction']['raw_response'] = response

        # Clean response
        fixed_code = clean_llm_response(response)
        result['slm_interaction']['cleaned_response'] = fixed_code

        print(f"   ✅ Got response ({len(fixed_code.split(chr(10)))} lines)")

        # Apply fix
        print(f"   💾 Replacing lines {code_block_info['start_line']}-{code_block_info['end_line']}...")
        success = replace_code_block_in_file(
            filepath,
            code_block_info['start_line'],
            code_block_info['end_line'],
            fixed_code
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
        print()

    # Save results
    output = {
        'timestamp': datetime.now().isoformat(),
        'model': model_name,
        'approach': 'SIMPLE PROMPT - Matching SFT training format',
        'prompt_format': 'Fix the buggy Java code:\\n{code}',
        'total': len(issues),
        'fixed': fixed,
        'failed': failed,
        'success_rate': f"{fixed/len(issues)*100:.1f}%",
        'results': results
    }

    with open('fix_results_SIMPLE_PROMPT.json', 'w') as f:
        json.dump(output, f, indent=2)

    print(f"\n{'='*80}")
    print(f"📊 FINAL RESULTS (SIMPLE PROMPT)")
    print(f"{'='*80}")
    print(f"Total issues: {len(issues)}")
    print(f"Fixed: {fixed}")
    print(f"Failed: {failed}")
    print(f"Success rate: {fixed/len(issues)*100:.1f}%")
    print(f"{'='*80}\n")
    print(f"Results saved to: fix_results_SIMPLE_PROMPT.json")
    print(f"\nNow run SonarQube analysis to see the REAL success rate!")

if __name__ == '__main__':
    fix_issues_simple_prompt()

