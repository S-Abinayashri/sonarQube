#!/usr/bin/env python3
"""
Step 1: Fetch all issues from SonarQube WITH CODE and save to JSON
"""
import json
import re
import requests
from requests.auth import HTTPBasicAuth

def clean_html_from_code(html_code):
    """Remove HTML tags from SonarQube code response"""
    # Remove all <span> tags and their attributes
    clean = re.sub(r'<span[^>]*>', '', html_code)
    clean = re.sub(r'</span>', '', clean)
    # Decode HTML entities
    clean = clean.replace('&lt;', '<')
    clean = clean.replace('&gt;', '>')
    clean = clean.replace('&amp;', '&')
    clean = clean.replace('&quot;', '"')
    return clean

def get_code_from_sonarqube(component, auth, base_url):
    """Get source code from SonarQube API"""
    try:
        response = requests.get(
            f"{base_url}/api/sources/show",
            params={'key': component},
            auth=auth,
            timeout=15
        )
        if response.status_code == 200:
            data = response.json()
            sources = data.get('sources', [])
            # Clean HTML and build code
            code_lines = []
            for line_data in sources:
                line_code = line_data[1]
                clean_code = clean_html_from_code(line_code)
                code_lines.append(clean_code)
            return '\n'.join(code_lines)
        return None
    except Exception as e:
        print(f"   ⚠️  Could not fetch code: {e}")
        return None

def fetch_sonar_issues(config_file='config_full_run.json'):
    """Fetch issues AND code from SonarQube API"""
    
    # Load config
    with open(config_file) as f:
        config = json.load(f)
    
    sonar = config['sonarqube']
    processing = config['processing']
    
    # API request for issues
    params = {
        'componentKeys': sonar['project_key'],
        'types': ','.join(processing['bug_types']),
        'severities': ','.join(processing['severities']),
        'ps': processing['max_issues'],
        'resolved': 'false'
    }
    
    print(f"🔍 Fetching issues from SonarQube...")
    print(f"   Host: {sonar['host']}")
    print(f"   Project: {sonar['project_key']}")
    
    url = f"{sonar['host']}/api/issues/search"
    auth = HTTPBasicAuth(sonar['username'], sonar['password'])
    
    response = requests.get(url, params=params, auth=auth, timeout=30)
    response.raise_for_status()
    
    issues = response.json()['issues']
    
    print(f"✅ Found {len(issues)} issues")
    print(f"\n📥 Now fetching source code for each issue...")
    
    # Fetch code for each issue
    components_cache = {}  # Cache to avoid duplicate API calls
    
    for idx, issue in enumerate(issues, 1):
        component = issue['component']
        
        # Get code from cache or fetch
        if component not in components_cache:
            print(f"   [{idx}/{len(issues)}] Fetching: {component.split('/')[-1]}")
            code = get_code_from_sonarqube(component, auth, sonar['host'])
            components_cache[component] = code
        else:
            code = components_cache[component]
        
        # Add code to issue
        issue['full_code'] = code
    
    print(f"\n✅ Fetched code for {len(components_cache)} unique files")
    
    # Save to file
    output_file = 'sonar_issues.json'
    with open(output_file, 'w') as f:
        json.dump(issues, f, indent=2)
    
    print(f"💾 Saved to: {output_file}")
    
    # Print summary
    print(f"\n📊 Issues by rule:")
    rules_count = {}
    for issue in issues:
        rule = issue['rule']
        rules_count[rule] = rules_count.get(rule, 0) + 1
    
    for rule, count in sorted(rules_count.items(), key=lambda x: x[1], reverse=True):
        print(f"   {rule}: {count}")
    
    print(f"\n✨ Ready! Each issue now has 'full_code' field")
    
    return issues

if __name__ == '__main__':
    fetch_sonar_issues()
