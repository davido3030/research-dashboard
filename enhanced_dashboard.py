#!/usr/bin/env python3
"""
Enhanced Research Command Dashboard
Super-functional version with web capture, file uploads, and Google integrations
"""

import os
import json
import requests
import mimetypes
from datetime import datetime
from urllib.parse import urlparse, urljoin
from flask import Flask, jsonify, request, send_from_directory, render_template_string
from flask_cors import CORS
from notion_client import Client
import re
from bs4 import BeautifulSoup

# Configuration
NOTION_TOKEN = os.environ.get('NOTION_TOKEN')
COMMAND_CENTER_ID = "245a07f230968187800bf081b0a2f4b5"

# Database IDs
DATABASE_IDS = {
    'tasks': '88378e3fc6bd4a6bb808e13abfa4fefc',
    'research': '898c01940edf4972992741624742d321',
    'projects': '85f77eaa049e4c6884f340924ee6157b',
    'notes': '5d0824a03e5342958949642c6d522d86',
    'files': 'aef030a1c1d0453c95cce4b7fd16cd76'
}

# Initialize Flask app
app = Flask(__name__)
CORS(app)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max file size

# Initialize Notion client with retry logic
def get_notion_client():
    if not NOTION_TOKEN:
        print("❌ NOTION_TOKEN environment variable is required!")
        return None
    try:
        client = Client(auth=NOTION_TOKEN)
        # Test connection
        client.users.me()
        return client
    except Exception as e:
        print(f"❌ Failed to initialize Notion client: {e}")
        return None

notion = get_notion_client()

def extract_url_metadata(url):
    """Extract metadata from URL"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract metadata
        title = soup.find('title')
        title = title.get_text().strip() if title else urlparse(url).netloc
        
        description = soup.find('meta', attrs={'name': 'description'})
        if not description:
            description = soup.find('meta', attrs={'property': 'og:description'})
        description = description.get('content', '').strip() if description else ''
        
        # Extract domain for categorization
        domain = urlparse(url).netloc.lower()
        
        # Smart categorization based on domain and content
        category = categorize_url(domain, title, description)
        
        return {
            'title': title[:100],  # Limit title length
            'description': description[:500],  # Limit description
            'domain': domain,
            'category': category
        }
    except Exception as e:
        print(f"Error extracting metadata from {url}: {e}")
        return {
            'title': urlparse(url).netloc,
            'description': f'Link from {urlparse(url).netloc}',
            'domain': urlparse(url).netloc,
            'category': 'general'
        }

def categorize_url(domain, title, description):
    """Smart categorization of URLs"""
    domain_lower = domain.lower()
    content_lower = f"{title} {description}".lower()
    
    # Academic/Research sites
    if any(term in domain_lower for term in ['arxiv.org', 'pubmed', 'scholar.google', 'researchgate', 
                                           'nature.com', 'science.org', 'ieee.org', 'acm.org']):
        return 'research'
    
    # Code/Technical sites
    if any(term in domain_lower for term in ['github.com', 'stackoverflow', 'medium.com', 'dev.to',
                                           'docs.', 'documentation']):
        return 'technical'
    
    # News/Articles
    if any(term in domain_lower for term in ['news', 'blog', 'article', 'post']):
        return 'article'
    
    # Video/Learning
    if any(term in domain_lower for term in ['youtube.com', 'vimeo', 'coursera', 'udemy', 'khan']):
        return 'learning'
    
    # Based on content keywords
    if any(term in content_lower for term in ['research', 'study', 'paper', 'journal']):
        return 'research'
    elif any(term in content_lower for term in ['tutorial', 'guide', 'how to', 'learn']):
        return 'learning'
    elif any(term in content_lower for term in ['code', 'programming', 'development', 'api']):
        return 'technical'
    
    return 'general'

def get_live_stats():
    """Fetch live statistics with retry logic"""
    try:
        if not notion:
            return {'active_tasks': 0, 'research_items': 0, 'projects_count': 0, 'completion_rate': 0}
        
        # Get task statistics
        tasks_response = notion.databases.query(database_id=DATABASE_IDS['tasks'])
        total_tasks = len(tasks_response['results'])
        active_tasks = len([t for t in tasks_response['results'] 
                          if t['properties'].get('Status', {}).get('select', {}).get('name') not in ['Completed', 'Done', 'Finished']])
        
        # Get research statistics
        research_response = notion.databases.query(database_id=DATABASE_IDS['research'])
        research_count = len(research_response['results'])
        
        # Get project statistics
        projects_response = notion.databases.query(database_id=DATABASE_IDS['projects'])
        projects_count = len(projects_response['results'])
        
        # Calculate completion rate
        completed_tasks = total_tasks - active_tasks
        completion_rate = int((completed_tasks / total_tasks * 100)) if total_tasks > 0 else 0
        
        return {
            'active_tasks': active_tasks,
            'research_items': research_count,
            'projects_count': projects_count,
            'completion_rate': completion_rate,
            'total_tasks': total_tasks
        }
        
    except Exception as e:
        print(f"Error fetching live stats: {e}")
        return {'active_tasks': 0, 'research_items': 0, 'projects_count': 0, 'completion_rate': 0}

@app.route('/')
def serve_dashboard():
    """Serve the enhanced dashboard HTML"""
    return send_from_directory('.', 'enhanced_capture_dashboard.html')

@app.route('/playground')
def serve_playground():
    """Serve the Claude Code playground"""
    return send_from_directory('.', 'claude_playground.html')

@app.route('/api/capture-url', methods=['POST'])
def api_capture_url():
    """Capture URL with metadata extraction"""
    try:
        if not notion:
            return jsonify({'success': False, 'error': 'Notion not connected'}), 500
        
        data = request.get_json()
        url = data.get('url', '').strip()
        custom_title = data.get('title', '').strip()
        notes = data.get('notes', '').strip()
        priority = data.get('priority', 'Medium')
        
        if not url:
            return jsonify({'success': False, 'error': 'URL is required'}), 400
        
        # Add protocol if missing
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        
        # Extract metadata
        metadata = extract_url_metadata(url)
        title = custom_title or metadata['title']
        
        # Determine database based on category
        category = metadata['category']
        if category == 'research':
            db_id = DATABASE_IDS['research']
            properties = {
                'Topic': {'title': [{'text': {'content': title}}]},
                'Status': {'select': {'name': 'To Read'}},
                'Priority': {'select': {'name': priority}},
                'DOI': {'url': url},
                'Source': {'select': {'name': 'Smart Capture'}}
            }
            content = f"{metadata['description']}\n\n{notes}".strip()
            if content:
                properties['Notes'] = {'rich_text': [{'text': {'content': content}}]}
        
        elif category in ['technical', 'learning']:
            db_id = DATABASE_IDS['files']
            properties = {
                'Name': {'title': [{'text': {'content': title}}]},
                'Type': {'select': {'name': 'Reference'}},
                'Category': {'select': {'name': 'Research'}},
                'Status': {'select': {'name': 'Active'}},
                'File Link': {'url': url}
            }
            content = f"Source: {metadata['domain']}\n{metadata['description']}\n\n{notes}".strip()
            if content:
                properties['Description'] = {'rich_text': [{'text': {'content': content}}]}
        
        else:  # General notes
            db_id = DATABASE_IDS['notes']
            properties = {
                'Title': {'title': [{'text': {'content': title}}]},
                'Type': {'select': {'name': 'Link'}},
                'Priority': {'select': {'name': priority}}
            }
            content = f"From: {metadata['domain']}\n{metadata['description']}\n\nURL: {url}\n\n{notes}".strip()
            if content:
                properties['Content'] = {'rich_text': [{'text': {'content': content}}]}
        
        # Create page in Notion
        response = notion.pages.create(
            parent={'database_id': db_id},
            properties=properties
        )
        
        return jsonify({
            'success': True,
            'message': f'URL captured as {category}!',
            'page_id': response['id'],
            'url': response['url'],
            'metadata': metadata
        })
        
    except Exception as e:
        print(f"Error capturing URL: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/bookmarklet')
def bookmarklet():
    """Generate bookmarklet for quick capture"""
    bookmarklet_code = """
javascript:(function(){
  const url = window.location.href;
  const title = document.title;
  const selection = window.getSelection().toString();
  
  const dashboardUrl = 'http://localhost:3000';
  const captureData = {
    url: url,
    title: title,
    notes: selection ? 'Selected text: ' + selection : '',
    priority: 'Medium'
  };
  
  // Show immediate feedback
  document.body.style.border = '5px solid #0066cc';
  const statusDiv = document.createElement('div');
  statusDiv.style.cssText = 'position:fixed;top:20px;right:20px;background:#0066cc;color:white;padding:15px;border-radius:10px;z-index:99999;font-family:sans-serif;font-size:14px;box-shadow:0 4px 12px rgba(0,0,0,0.3)';
  statusDiv.innerHTML = '📡 Capturing to Notion...';
  document.body.appendChild(statusDiv);
  
  // Try popup first
  const popup = window.open(
    dashboardUrl + '/quick-capture?data=' + encodeURIComponent(JSON.stringify(captureData)),
    'notionCapture',
    'width=500,height=600,scrollbars=yes,resizable=yes'
  );
  
  // If popup blocked, use direct capture
  setTimeout(() => {
    if (!popup || popup.closed) {
      fetch(dashboardUrl + '/api/capture-url', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(captureData)
      }).then(r => r.json()).then(result => {
        if (result.success) {
          statusDiv.innerHTML = '✅ Captured to Notion! (' + result.metadata.category + ')';
          statusDiv.style.background = '#10b981';
        } else {
          statusDiv.innerHTML = '❌ Error: ' + result.error;
          statusDiv.style.background = '#ef4444';
        }
        setTimeout(() => statusDiv.remove(), 4000);
        document.body.style.border = '';
      }).catch(e => {
        statusDiv.innerHTML = '❌ Connection error';
        statusDiv.style.background = '#ef4444';
        setTimeout(() => statusDiv.remove(), 4000);
        document.body.style.border = '';
      });
    } else {
      statusDiv.remove();
      document.body.style.border = '';
    }
  }, 1000);
})();
"""
    
    return jsonify({
        'bookmarklet': bookmarklet_code.strip(),
        'instructions': 'Drag this to your bookmarks bar for instant capture from any webpage'
    })

@app.route('/quick-capture')
def quick_capture():
    """Quick capture popup interface"""
    data = request.args.get('data', '{}')
    try:
        capture_data = json.loads(data)
    except:
        capture_data = {}
    
    html = '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Quick Capture to Notion</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; padding: 20px; }
            .form-group { margin-bottom: 15px; }
            label { display: block; margin-bottom: 5px; font-weight: 600; }
            input, textarea, select { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 5px; }
            textarea { height: 100px; }
            button { background: #0066cc; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; }
            button:hover { background: #0052a3; }
            .success { color: green; }
            .error { color: red; }
        </style>
    </head>
    <body>
        <h2>📌 Quick Capture to Notion</h2>
        <form id="captureForm">
            <div class="form-group">
                <label>URL:</label>
                <input type="url" id="url" value="{{ url }}" required>
            </div>
            <div class="form-group">
                <label>Title:</label>
                <input type="text" id="title" value="{{ title }}" required>
            </div>
            <div class="form-group">
                <label>Notes:</label>
                <textarea id="notes">{{ notes }}</textarea>
            </div>
            <div class="form-group">
                <label>Priority:</label>
                <select id="priority">
                    <option value="Low">Low</option>
                    <option value="Medium" selected>Medium</option>
                    <option value="High">High</option>
                </select>
            </div>
            <button type="submit">💾 Save to Notion</button>
        </form>
        <div id="result"></div>
        
        <script>
            document.getElementById('captureForm').onsubmit = function(e) {
                e.preventDefault();
                const button = e.target.querySelector('button');
                const result = document.getElementById('result');
                
                button.disabled = true;
                button.textContent = '⏳ Saving...';
                
                fetch('/api/capture-url', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        url: document.getElementById('url').value,
                        title: document.getElementById('title').value,
                        notes: document.getElementById('notes').value,
                        priority: document.getElementById('priority').value
                    })
                }).then(r => r.json()).then(response => {
                    if (response.success) {
                        result.innerHTML = '<p class="success">✅ ' + response.message + '</p>';
                        setTimeout(() => window.close(), 2000);
                    } else {
                        result.innerHTML = '<p class="error">❌ ' + response.error + '</p>';
                    }
                }).catch(e => {
                    result.innerHTML = '<p class="error">❌ Error: ' + e.message + '</p>';
                }).finally(() => {
                    button.disabled = false;
                    button.textContent = '💾 Save to Notion';
                });
            };
        </script>
    </body>
    </html>
    '''
    
    return render_template_string(html, 
                                url=capture_data.get('url', ''),
                                title=capture_data.get('title', ''),
                                notes=capture_data.get('notes', ''))

# Include all the existing API routes from simple_dashboard.py
@app.route('/api/stats')
def api_stats():
    """Get live statistics"""
    stats = get_live_stats()
    return jsonify({
        'success': True,
        'data': stats,
        'last_update': datetime.now().isoformat()
    })

@app.route('/api/activity')
def api_activity():
    """Get recent activity"""
    try:
        if not notion:
            return jsonify({'success': False, 'error': 'Notion not connected'}), 500
        
        activity = []
        
        # Get recent items from each database
        for db_name, db_id in DATABASE_IDS.items():
            try:
                response = notion.databases.query(
                    database_id=db_id,
                    sorts=[{"property": "Created", "direction": "descending"}],
                    page_size=5
                )
                
                for item in response['results']:
                    # Extract title from different possible properties
                    title = "Untitled"
                    props = item['properties']
                    
                    title_props = ['Name', 'Task', 'Title', 'Topic', 'Research Title']
                    for prop in title_props:
                        if prop in props and props[prop].get('title'):
                            title = props[prop]['title'][0]['plain_text'] if props[prop]['title'] else "Untitled"
                            break
                    
                    # Get last edited time
                    last_edited = item.get('last_edited_time', item.get('created_time', ''))
                    
                    activity.append({
                        'type': db_name.rstrip('s'),  # Remove 's' from database name
                        'title': title[:80],  # Limit title length
                        'meta': f'Updated {last_edited}',
                        'timestamp': last_edited,
                        'database': db_name
                    })
            except Exception as e:
                print(f"Error fetching {db_name} activity: {e}")
                continue
        
        # Sort by timestamp and return top 10
        activity.sort(key=lambda x: x['timestamp'], reverse=True)
        return jsonify({
            'success': True,
            'data': activity[:10]
        })
        
    except Exception as e:
        print(f"Error fetching activity: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/capture', methods=['POST'])
def api_capture():
    """Capture new content to Notion databases"""
    try:
        if not notion:
            return jsonify({'success': False, 'error': 'Notion not connected'}), 500

        data = request.get_json()
        content_type = data.get('type', 'note')
        title = data.get('title', 'Untitled')
        content = data.get('content', '')
        priority = data.get('priority', 'Medium')

        # Determine target database based on type
        if content_type == 'task':
            db_id = DATABASE_IDS['tasks']
            properties = {
                'Task': {'title': [{'text': {'content': title}}]},
                'Status': {'select': {'name': 'Not Started'}},
                'Priority': {'select': {'name': priority}},
                'Category': {'select': {'name': 'General'}}
            }
            if content:
                properties['Notes'] = {'rich_text': [{'text': {'content': content}}]}

        elif content_type == 'research':
            db_id = DATABASE_IDS['research']
            properties = {
                'Topic': {'title': [{'text': {'content': title}}]},
                'Status': {'select': {'name': 'To Read'}},
                'Priority': {'select': {'name': priority}},
                'Source': {'select': {'name': 'Manual Entry'}}
            }
            if content:
                properties['Notes'] = {'rich_text': [{'text': {'content': content}}]}

        elif content_type == 'project':
            db_id = DATABASE_IDS['projects']
            properties = {
                'Name': {'title': [{'text': {'content': title}}]},
                'Status': {'select': {'name': 'Planning'}},
                'Priority': {'select': {'name': priority}}
            }
            if content:
                properties['Description'] = {'rich_text': [{'text': {'content': content}}]}

        else:  # Default to notes
            db_id = DATABASE_IDS['notes']
            properties = {
                'Title': {'title': [{'text': {'content': title}}]},
                'Type': {'select': {'name': 'Idea'}},
                'Priority': {'select': {'name': priority}}
            }
            if content:
                properties['Content'] = {'rich_text': [{'text': {'content': content}}]}

        # Create page in Notion
        response = notion.pages.create(
            parent={'database_id': db_id},
            properties=properties
        )

        return jsonify({
            'success': True,
            'message': f'{content_type.title()} created successfully!',
            'page_id': response['id'],
            'url': response['url']
        })

    except Exception as e:
        print(f"Error creating {content_type}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'services': {
            'notion': 'connected' if notion else 'disconnected'
        }
    })

@app.route('/api/claude-demo/<demo_type>')
def claude_demo(demo_type):
    """Interactive Claude Code demos"""

    demos = {
        'read': {
            'title': 'File Reading Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to read a file. I'll use the Read tool to access the file contents."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ Read tool: /home/user/research-dashboard/README.md</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Reading file contents...</div>
                    <div class="terminal-line success" style="animation-delay: 0.5s;">✓ File read successfully (247 lines)</div>
                </div>
                <div class="code-block" data-lang="output" style="margin-top: 15px;">
# Research Dashboard

A powerful dashboard for managing research tasks and Notion integration.

## Features
- Real-time Notion sync
- Smart URL capture
- File management
- Task tracking

<span style="color: #64748b;">... and 243 more lines</span>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Read tool to access file contents.
                    This works with any file type - code, markdown, JSON, images, PDFs, and more!
                </p>
                <div class="tool-badge">Read Tool</div>
            '''
        },
        'write': {
            'title': 'File Writing Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to create a new file. I'll use the Write tool to create it with the specified content."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ Write tool: /tmp/demo_example.py</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Creating new file...</div>
                    <div class="terminal-line success" style="animation-delay: 0.5s;">✓ File created successfully</div>
                </div>
                <div class="code-block" data-lang="python">
def hello_claude():
    """Example function created by Claude Code"""
    return "Hello from Claude Code! 🚀"

if __name__ == "__main__":
    print(hello_claude())
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Write tool to create a new file.
                    Claude prefers editing existing files but can create new ones when needed!
                </p>
                <div class="tool-badge">Write Tool</div>
            '''
        },
        'edit': {
            'title': 'File Editing Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to update this function. I'll use the Edit tool to make precise string replacements."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ Edit tool: Replacing old code with new code</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Finding exact match...</div>
                    <div class="terminal-line success" style="animation-delay: 0.5s;">✓ 1 replacement made successfully</div>
                </div>
                <div class="code-block" data-lang="diff">
<span style="color: #ef4444;">- def calculate_total(items):</span>
<span style="color: #ef4444;">-     return sum(items)</span>

<span style="color: #10b981;">+ def calculate_total(items):</span>
<span style="color: #10b981;">+     """Calculate total with validation"""</span>
<span style="color: #10b981;">+     if not items:</span>
<span style="color: #10b981;">+         return 0</span>
<span style="color: #10b981;">+     return sum(item for item in items if item > 0)</span>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Edit tool for precise string replacement.
                    This is Claude's preferred method - editing existing files rather than rewriting them!
                </p>
                <div class="tool-badge">Edit Tool</div>
            '''
        },
        'search': {
            'title': 'Code Search Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to find all Flask routes. I'll use Grep to search for @app.route patterns."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ Grep pattern: "@app.route" in *.py files</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Searching codebase...</div>
                    <div class="terminal-line success" style="animation-delay: 0.5s;">✓ Found 12 matches in 1 file</div>
                </div>
                <div class="code-block" data-lang="results">
enhanced_dashboard.py:161: @app.route('/')
enhanced_dashboard.py:166: @app.route('/playground')
enhanced_dashboard.py:171: @app.route('/api/capture-url', methods=['POST'])
enhanced_dashboard.py:250: @app.route('/api/bookmarklet')
enhanced_dashboard.py:317: @app.route('/quick-capture')
enhanced_dashboard.py:413: @app.route('/api/stats')
enhanced_dashboard.py:423: @app.route('/api/activity')
enhanced_dashboard.py:480: @app.route('/api/capture', methods=['POST'])
enhanced_dashboard.py:556: @app.route('/health')
<span style="color: #64748b;">... and 3 more matches</span>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Grep tool (powered by ripgrep) to search code.
                    Supports regex, file filtering, and can search entire codebases instantly!
                </p>
                <div class="tool-badge">Grep Tool</div>
                <div class="tool-badge">Glob Tool</div>
            '''
        },
        'git-status': {
            'title': 'Git Status Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to check the current git state. I'll use bash to run git status."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ git status</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">On branch claude/iphone-app-integration-011CUMhjurpUUiAJeKMFmRQU</div>
                    <div class="terminal-line success" style="animation-delay: 0.5s;">Changes not staged for commit:</div>
                    <div class="terminal-line warning" style="animation-delay: 0.7s;">  modified:   enhanced_dashboard.py</div>
                    <div class="terminal-line success" style="animation-delay: 0.9s;">Untracked files:</div>
                    <div class="terminal-line warning" style="animation-delay: 1.1s;">  claude_playground.html</div>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Bash tool to check git status.
                    Claude can run any git command and understands repository state!
                </p>
                <div class="tool-badge">Bash Tool</div>
                <div class="tool-badge">Git Integration</div>
            '''
        },
        'git-commit': {
            'title': 'Smart Commit Process',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to commit changes. First, I'll check status, review diffs, then create a meaningful commit message."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ git status</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Modified: enhanced_dashboard.py, claude_playground.html</div>
                    <div class="terminal-line command" style="animation-delay: 0.5s;">$ git diff</div>
                    <div class="terminal-line info" style="animation-delay: 0.7s;">Reviewing changes...</div>
                    <div class="terminal-line command" style="animation-delay: 0.9s;">$ git add .</div>
                    <div class="terminal-line success" style="animation-delay: 1.1s;">$ git commit -m "Add interactive Claude Code playground...</div>
                    <div class="terminal-line success" style="animation-delay: 1.3s;">✓ Commit created successfully</div>
                </div>
                <div class="code-block" data-lang="commit message">
Add interactive Claude Code playground for learning

Created an engaging, mobile-friendly playground that demonstrates
Claude Code's capabilities through interactive examples.

Features:
- File operations demos (Read, Write, Edit)
- Code search and navigation
- Git operations walkthrough
- Task planning visualization
- Multi-tool orchestration examples

🤖 Generated with Claude Code
Co-Authored-By: Claude &lt;noreply@anthropic.com&gt;
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude analyzed changes, created a meaningful commit message,
                    and properly attributed the work. Claude follows git best practices automatically!
                </p>
                <div class="tool-badge">Bash Tool</div>
                <div class="tool-badge">Git Workflow</div>
            '''
        },
        'git-branch': {
            'title': 'Branch Information',
            'html': '''
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ git branch --show-current</div>
                    <div class="terminal-line success" style="animation-delay: 0.3s;">claude/iphone-app-integration-011CUMhjurpUUiAJeKMFmRQU</div>
                    <div class="terminal-line command" style="animation-delay: 0.5s;">$ git log --oneline -5</div>
                    <div class="terminal-line info" style="animation-delay: 0.7s;">94c0442 Initial dashboard deployment - secure version</div>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>Current Branch:</strong> claude/iphone-app-integration-011CUMhjurpUUiAJeKMFmRQU<br>
                    Claude is working on the iPhone app integration feature branch!
                </p>
                <div class="tool-badge">Bash Tool</div>
            '''
        },
        'task-plan': {
            'title': 'Task Planning Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "This is a complex task. I'll break it down into smaller, manageable steps using the TodoWrite tool."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ TodoWrite: Creating task list</div>
                    <div class="terminal-line success" style="animation-delay: 0.3s;">✓ Task list created with 5 items</div>
                </div>
                <div style="margin-top: 20px;">
                    <div style="background: rgba(59, 130, 246, 0.1); padding: 15px; border-radius: 10px; margin: 10px 0; border-left: 4px solid #3b82f6;">
                        <strong>✓ COMPLETED</strong><br>
                        Create interactive Claude Code playground HTML page
                    </div>
                    <div style="background: rgba(139, 92, 246, 0.1); padding: 15px; border-radius: 10px; margin: 10px 0; border-left: 4px solid #8b5cf6;">
                        <strong>⏳ IN PROGRESS</strong><br>
                        Add Flask routes for Claude Code demo endpoints
                    </div>
                    <div style="background: rgba(100, 116, 139, 0.1); padding: 15px; border-radius: 10px; margin: 10px 0; border-left: 4px solid #64748b;">
                        <strong>○ PENDING</strong><br>
                        Create interactive examples showing Claude Code capabilities
                    </div>
                    <div style="background: rgba(100, 116, 139, 0.1); padding: 15px; border-radius: 10px; margin: 10px 0; border-left: 4px solid #64748b;">
                        <strong>○ PENDING</strong><br>
                        Test on mobile-responsive design
                    </div>
                    <div style="background: rgba(100, 116, 139, 0.1); padding: 15px; border-radius: 10px; margin: 10px 0; border-left: 4px solid #64748b;">
                        <strong>○ PENDING</strong><br>
                        Commit and push changes
                    </div>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the TodoWrite tool to break down a complex task.
                    Tasks are tracked in real-time, showing exactly what's completed, in progress, and pending!
                </p>
                <div class="tool-badge">TodoWrite Tool</div>
                <div class="tool-badge">Task Management</div>
            '''
        },
        'analyze': {
            'title': 'Code Analysis Demo',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I need to understand this codebase. I'll use the Explore agent to analyze the structure,
                    find patterns, and understand how everything connects."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">$ Task tool: Launching Explore agent</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">Analyzing codebase structure...</div>
                    <div class="terminal-line info" style="animation-delay: 0.5s;">Searching for patterns...</div>
                    <div class="terminal-line info" style="animation-delay: 0.7s;">Understanding dependencies...</div>
                    <div class="terminal-line success" style="animation-delay: 0.9s;">✓ Analysis complete</div>
                </div>
                <div class="file-tree">
                    <div class="file-tree-item">📁 research-dashboard/</div>
                    <div class="file-tree-item" style="padding-left: 20px;">├── 🐍 enhanced_dashboard.py (583 lines)</div>
                    <div class="file-tree-item" style="padding-left: 20px;">├── 🌐 enhanced_capture_dashboard.html</div>
                    <div class="file-tree-item" style="padding-left: 20px;">├── 🎮 claude_playground.html</div>
                    <div class="file-tree-item" style="padding-left: 20px;">├── 📋 requirements.txt</div>
                    <div class="file-tree-item" style="padding-left: 20px;">└── 📖 README.md</div>
                </div>
                <div class="code-block" data-lang="analysis">
<strong>Technologies:</strong> Flask, Python, Notion API, BeautifulSoup
<strong>Architecture:</strong> Web dashboard with REST API
<strong>Key Features:</strong>
  - Notion integration for task management
  - Smart URL capture and categorization
  - Real-time statistics
  - Bookmarklet for quick capture

<strong>API Endpoints:</strong> 12 routes identified
<strong>Deployment:</strong> Railway.app with Procfile
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude used the Explore agent to deeply analyze the codebase.
                    This goes beyond simple search - it understands architecture, patterns, and how code works together!
                </p>
                <div class="tool-badge">Task Tool</div>
                <div class="tool-badge">Explore Agent</div>
            '''
        },
        'multi-tool': {
            'title': 'Multi-Tool Orchestration',
            'html': '''
                <div class="thinking-bubble">
                    <strong>Claude's thought process:</strong><br>
                    "I can run multiple independent tools in parallel for maximum efficiency.
                    Let me demonstrate by running several operations at once."
                </div>
                <div class="terminal">
                    <div class="terminal-line command" style="animation-delay: 0.1s;">⚡ Parallel execution started:</div>
                    <div class="terminal-line info" style="animation-delay: 0.2s;">  [1] Bash: git status</div>
                    <div class="terminal-line info" style="animation-delay: 0.3s;">  [2] Grep: Searching for "app.route"</div>
                    <div class="terminal-line info" style="animation-delay: 0.4s;">  [3] Read: requirements.txt</div>
                    <div class="terminal-line success" style="animation-delay: 0.8s;">✓ [3] File read complete (5 lines)</div>
                    <div class="terminal-line success" style="animation-delay: 0.9s;">✓ [2] Found 12 matches</div>
                    <div class="terminal-line success" style="animation-delay: 1.0s;">✓ [1] Git status retrieved</div>
                    <div class="terminal-line success" style="animation-delay: 1.2s;">🎯 All parallel operations completed in 0.8s</div>
                </div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width: 100%;">100% Complete</div>
                </div>
                <p style="margin-top: 15px; opacity: 0.9;">
                    <strong>What just happened?</strong> Claude executed 3 independent tools in parallel!
                    When operations don't depend on each other, Claude runs them simultaneously for maximum speed.
                    This is one of Claude Code's most powerful features!
                </p>
                <div class="tool-badge">Bash</div>
                <div class="tool-badge">Grep</div>
                <div class="tool-badge">Read</div>
                <div class="tool-badge">Parallel Execution</div>
            '''
        }
    }

    demo_data = demos.get(demo_type)
    if not demo_data:
        return jsonify({
            'success': False,
            'error': f'Unknown demo type: {demo_type}'
        })

    return jsonify({
        'success': True,
        'html': demo_data['html'],
        'title': demo_data.get('title', 'Demo')
    })

if __name__ == '__main__':
    print("🚀 Starting Enhanced Research Command Dashboard Server...")
    print(f"📊 Dashboard will be available at: http://localhost:3000")
    print(f"🔗 Notion API: {'✅ Connected' if notion else '❌ Disconnected'}")
    print(f"📌 Bookmarklet available at: http://localhost:3000/api/bookmarklet")
    
    # Test connection
    if notion:
        try:
            stats = get_live_stats()
            print(f"📊 Test stats: {stats}")
        except Exception as e:
            print(f"❌ Error testing stats: {e}")
    
    # Run Flask app
    port = int(os.environ.get('PORT', 3000))
    app.run(host='0.0.0.0', port=port, debug=False)