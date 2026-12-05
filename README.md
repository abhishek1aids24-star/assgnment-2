# StudyMate AI – Multi-Agent Study Material & Quiz Generator

An AI-powered learning platform that helps students understand study materials, generate quizzes, and get reliable answers from academic documents using Retrieval-Augmented Generation (RAG) and multi-agent AI workflows.

## 🚀 Features

- **Document-Based Learning:** Upload study materials and ask questions based on the provided documents.
- **RAG-Based Question Answering:** Retrieves relevant information from documents to generate contextual answers.
- **AI Quiz Generation:** Automatically generates quizzes from uploaded study materials.
- **Citation Validation:** Validates generated answers and their supporting references.
- **Teacher Approval Workflow:** Generated quizzes can be sent for teacher approval before being finalized.
- **Verified Email:** Sends approved quizzes through Gmail and verifies email receipt.
- **Multi-Agent Architecture:** Uses specialized agents to handle different tasks.
- **A2A Communication:** Supports communication between agent services.

## 🛠️ Tech Stack

- **Frontend:** Streamlit
- **Backend:** Python, FastAPI
- **AI Workflow:** Multi-Agent Architecture
- **RAG:** Retrieval-Augmented Generation
- **Vector Storage:** ChromaDB
- **Automation:** n8n
- **Communication:** A2A
- **Email Integration:** Gmail OAuth2 API

## 🏗️ Project Structure

```text
StudyMate_AI/
│
├── api/
│   ├── main.py
│   └── a2a_server.py
│
├── app/
│   ├── a2a_client.py
│   ├── config.py
│   ├── crew_agents.py
│   ├── rag.py
│   ├── storage.py
│   ├── validation.py
│   └── workflow.py
│
├── docs/
│   ├── architecture.md
│   ├── evidence_checklist.md
│   └── workflow.mmd
│
├── n8n/
│   └── studymate_workflow.json
│
├── sample_documents/
│
├── tests/
│
├── streamlit_app.py
├── requirements.txt
├── pyproject.toml
├── .env.example
└── README.md
```

## ⚙️ Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/abhishek1aids24-star/assgnment-2.git
cd assgnment-2
```

### 2. Create Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file using `.env.example`.

Add the required API keys and service configuration.

Do not upload your `.env` file to GitHub.

### 5. Start the Backend

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

### 6. Start the Streamlit Application

```bash
streamlit run streamlit_app.py
```

### 7. Configure n8n

- Start your local n8n instance.
- Import `n8n/studymate_workflow.json`.
- Configure Gmail OAuth2 credentials.
- Activate the workflow.
- Configure the production webhook URLs in your `.env` file.

Refer to the project configuration and environment example for the required settings.

## 🔄 Workflow

1. Student uploads study material.
2. RAG retrieves relevant document information.
3. AI agents process the request.
4. The system generates study answers or quizzes.
5. Generated quizzes go through teacher approval.
6. Approved quizzes are sent through Gmail.
7. The system checks the recipient inbox for email verification.

## 🧪 Testing

Run the test suite using:

```bash
pytest
```

## 🔐 Security

- Keep API keys and credentials inside `.env`.
- Never commit secrets or OAuth credentials.
- Use `.env.example` for sharing configuration requirements.

## 👨‍💻 Contributors

**Abhishek Yadav**

GitHub: [abhishek1aids24-star](https://github.com/abhishek1aids24-star)

---

⭐ If you find this project interesting, consider giving it a star!
