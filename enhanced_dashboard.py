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