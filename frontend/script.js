// API base URL - use relative path to work from any host
const API_URL = '/api';

// Global state
let currentSessionId = null;
let activeRequest = null; // The query awaiting a response; a new chat abandons it

// DOM elements
let chatMessages, chatInput, sendButton, totalCourses, courseTitles;

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    // Get DOM elements after page loads
    chatMessages = document.getElementById('chatMessages');
    chatInput = document.getElementById('chatInput');
    sendButton = document.getElementById('sendButton');
    totalCourses = document.getElementById('totalCourses');
    courseTitles = document.getElementById('courseTitles');
    
    setupEventListeners();
    updateThemeToggleLabel();
    createNewSession();
    loadCourseStats();
});

// Event Listeners
function setupEventListeners() {
    // Chat functionality
    sendButton.addEventListener('click', sendMessage);
    chatInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });
    
    document.getElementById('newChatButton').addEventListener('click', startNewChat);
    document.getElementById('themeToggle').addEventListener('click', toggleTheme);
    
    // Suggested questions
    document.querySelectorAll('.suggested-item').forEach(button => {
        button.addEventListener('click', (e) => {
            const question = e.target.getAttribute('data-question');
            chatInput.value = question;
            sendMessage();
        });
    });
}


// Theme Functions
// Dark is the default; the inline script in index.html applies a saved light theme
function toggleTheme() {
    const root = document.documentElement;
    const theme = root.dataset.theme === 'light' ? 'dark' : 'light';
    root.dataset.theme = theme;
    updateThemeToggleLabel();
    
    try {
        localStorage.setItem('theme', theme);
    } catch (error) {
        console.error('Error saving theme:', error);
    }
}

// Name the action the button performs, for screen readers and the tooltip
function updateThemeToggleLabel() {
    const nextTheme = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    const button = document.getElementById('themeToggle');
    button.title = `Switch to ${nextTheme} theme`;
    button.setAttribute('aria-label', button.title);
}


// Chat Functions
async function sendMessage() {
    const query = chatInput.value.trim();
    if (!query) return;

    // Disable input
    chatInput.value = '';
    chatInput.disabled = true;
    sendButton.disabled = true;

    // Add user message
    addMessage(query, 'user');

    // Add loading message - create a unique container for it
    const loadingMessage = createLoadingMessage();
    chatMessages.appendChild(loadingMessage);
    chatMessages.scrollTop = chatMessages.scrollHeight;

    const request = { sessionId: currentSessionId };
    activeRequest = request;

    try {
        const response = await fetch(`${API_URL}/query`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                query: query,
                session_id: currentSessionId
            })
        });

        if (!response.ok) throw new Error('Query failed');

        const data = await response.json();
        request.sessionId = data.session_id;
        
        // Ignore the answer if a new chat was started while waiting
        if (activeRequest !== request) return;
        
        // Update session ID if new
        if (!currentSessionId) {
            currentSessionId = data.session_id;
        }

        // Replace loading message with response
        loadingMessage.remove();
        addMessage(data.answer, 'assistant', data.sources);

    } catch (error) {
        if (activeRequest !== request) return;
        
        // Replace loading message with error
        loadingMessage.remove();
        addMessage(`Error: ${error.message}`, 'assistant');
    } finally {
        if (activeRequest === request) {
            activeRequest = null;
            enableInput();
        } else {
            // The chat was abandoned, and the server is now done with its session
            deleteSession(request.sessionId);
        }
    }
}

function enableInput() {
    chatInput.disabled = false;
    sendButton.disabled = false;
    chatInput.focus();
}

function createLoadingMessage() {
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message assistant';
    messageDiv.innerHTML = `
        <div class="message-content">
            <div class="loading">
                <span></span>
                <span></span>
                <span></span>
            </div>
        </div>
    `;
    return messageDiv;
}

function addMessage(content, type, sources = null, isWelcome = false) {
    const messageId = Date.now();
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${type}${isWelcome ? ' welcome-message' : ''}`;
    messageDiv.id = `message-${messageId}`;
    
    // Convert markdown to HTML for assistant messages
    const displayContent = type === 'assistant' ? marked.parse(content) : escapeHtml(content);
    
    messageDiv.innerHTML = `<div class="message-content">${displayContent}</div>`;
    
    if (sources && sources.length > 0) {
        messageDiv.appendChild(createSourcesElement(sources));
    }
    
    chatMessages.appendChild(messageDiv);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    
    return messageId;
}

// Build the collapsible sources list, linking each source to its lesson when possible
function createSourcesElement(sources) {
    const details = document.createElement('details');
    details.className = 'sources-collapsible';
    
    const summary = document.createElement('summary');
    summary.className = 'sources-header';
    summary.textContent = 'Sources';
    
    const content = document.createElement('div');
    content.className = 'sources-content';
    
    sources.forEach((source, index) => {
        if (index > 0) content.append(', ');
        
        // Only link web URLs; anything else is shown as plain text
        if (/^https?:\/\//i.test(source.url || '')) {
            const link = document.createElement('a');
            link.href = source.url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.textContent = source.label;
            content.append(link);
        } else {
            content.append(source.label);
        }
    });
    
    details.append(summary, content);
    return details;
}

// Helper function to escape HTML for user messages
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Removed removeMessage function - no longer needed since we handle loading differently

async function createNewSession() {
    currentSessionId = null;
    chatMessages.innerHTML = '';
    addMessage('Welcome to the Course Materials Assistant! I can help you with questions about courses, lessons and specific content. What would you like to know?', 'assistant', null, true);
}

// Clear the conversation and start over with a new session
function startNewChat() {
    const oldSessionId = currentSessionId;
    const wasWaiting = activeRequest !== null;
    
    activeRequest = null;
    createNewSession();
    chatInput.value = '';
    enableInput();
    
    // If a query is still running, sendMessage deletes its session once it finishes
    if (!wasWaiting) deleteSession(oldSessionId);
}

// Remove a session from the server. A failure doesn't affect the current chat.
async function deleteSession(sessionId) {
    if (!sessionId) return;
    
    try {
        const response = await fetch(`${API_URL}/sessions/${encodeURIComponent(sessionId)}`, {
            method: 'DELETE'
        });
        if (!response.ok) throw new Error(`Status ${response.status}`);
    } catch (error) {
        console.error('Error deleting session:', error);
    }
}

// Load course statistics
async function loadCourseStats() {
    try {
        console.log('Loading course stats...');
        const response = await fetch(`${API_URL}/courses`);
        if (!response.ok) throw new Error('Failed to load course stats');
        
        const data = await response.json();
        console.log('Course data received:', data);
        
        // Update stats in UI
        if (totalCourses) {
            totalCourses.textContent = data.total_courses;
        }
        
        // Update course titles
        if (courseTitles) {
            if (data.course_titles && data.course_titles.length > 0) {
                courseTitles.innerHTML = data.course_titles
                    .map(title => `<div class="course-title-item">${title}</div>`)
                    .join('');
            } else {
                courseTitles.innerHTML = '<span class="no-courses">No courses available</span>';
            }
        }
        
    } catch (error) {
        console.error('Error loading course stats:', error);
        // Set default values on error
        if (totalCourses) {
            totalCourses.textContent = '0';
        }
        if (courseTitles) {
            courseTitles.innerHTML = '<span class="error">Failed to load courses</span>';
        }
    }
}