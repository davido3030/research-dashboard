# 🧠 Research Command Dashboard

Enhanced research automation dashboard with real-time Notion integration, smart capture, and web interface.

## ✨ Features

- **Real-time Notion Integration**: Live data from your Command Center
- **Smart Content Capture**: URLs, tasks, research, projects, and notes
- **AI-Powered Categorization**: Automatic content analysis and routing
- **Multi-device Access**: Works from any computer, any browser
- **Modern UI**: Professional dashboard with real-time updates

## 🚀 Quick Start

### Local Development

1. **Clone and Install**:
```bash
git clone https://github.com/davido3030/research-dashboard.git
cd research-dashboard
pip install -r requirements.txt
```

2. **Set Environment Variables**:
```bash
export NOTION_TOKEN="your_notion_token_here"
```

3. **Run Dashboard**:
```bash
python enhanced_dashboard.py
```

4. **Access**: http://localhost:3000

### Railway Deployment

1. **Fork this repository**
2. **Connect to Railway**: https://railway.app
3. **Add Environment Variable**: `NOTION_TOKEN` = your token
4. **Deploy**: Railway auto-detects Python and deploys!

## 🔧 Configuration

### Environment Variables

- `NOTION_TOKEN`: Your Notion integration token (required)
- `PORT`: Server port (default: 3000)
- `FLASK_ENV`: Environment mode (production/development)

### Notion Setup

1. Create a Notion integration at https://www.notion.so/my-integrations
2. Copy your Internal Integration Token
3. Share your databases with the integration

## 📊 API Endpoints

- `GET /` - Dashboard interface
- `GET /health` - Health check
- `GET /api/stats` - Live statistics
- `POST /api/capture` - Content capture
- `POST /api/capture-url` - URL capture

## 🌍 Access from Any Computer

Your deployed dashboard will be accessible from any computer at your Railway URL!

## 📝 License

MIT License - feel free to fork and customize!