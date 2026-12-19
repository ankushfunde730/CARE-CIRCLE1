# The Care Circle
### Agentic AI-Powered Elderly Care, Safety and Coordination Platform

**The Care Circle** helps elderly people living independently stay safely connected with family members, neighbours, caregivers, and their family doctor through a real **LangGraph multi-agent system**, **OTP-verified task completion**, **bilingual English/Hindi voice interaction**, and **one-tap emergency assistance (108 + verified Nagpur hospitals)**.

---

## Key Capabilities

1. **Multi-Agent Care Intelligence (LangGraph `StateGraph`)**
   - **Privacy and Consent Agent** — blocks neighbours from private medical records and audits sensitive access.
   - **Check-in Monitor Agent** — detects missed and repeated missed check-ins (never auto-escalates routine misses to medical emergencies).
   - **Care Coordination Agent** — tracks task assignments, duplicates, and overdue responsibilities.
   - **Task Verification Agent** — enforces backend CSPRNG 6-digit OTP verification with HMAC-SHA256 hashing, expiry, attempt limits, rate limits, and replay protection.
   - **Follow-up Agent** — prepares gentle reminders and follow-up notifications.
   - **Alert and Emergency Agent** — synthesizes prioritized alerts recommending human intervention.
   - Uses optional OpenAI LLM summary enrichment when `OPENAI_API_KEY` is configured; otherwise runs deterministic **rule-based fallback** clearly labelled in the UI.

2. **Secure OTP-Based Task Verification**
   - Neighbours and caregivers **cannot** directly mark tasks as completed.
   - They can only click **Request Completion Verification**, which sends a time-limited, hashed OTP **exclusively** to the elderly resident's private Demo SMS Inbox.
   - Wrong attempts, expiry, resend cooldown, prior OTP invalidation, and replay attacks are enforced on the backend.
   - Direct bypass endpoints (`/complete`) and helper attempts to read `/api/notifications/sms-inbox` or call `/verify-otp` return `403 Forbidden` and are recorded in the Audit Log.

3. **Dedicated Elderly-Friendly Dashboard & Bilingual Voice Assistant**
   - Simplified high-contrast layout with **EMERGENCY HELP** and **BOOK DOCTOR APPOINTMENT** prominently at the top.
   - Full English & simple conversational Hindi (**हिंदी**) switching powered by `i18next` and persisted in the user profile.
   - Consent-based Web Speech API voice assistant (`en-IN` / `hi-IN`) with adjustable speech speed, stop/repeat controls, confirmation for sensitive calls/emergencies, and text fallback.

4. **Emergency Assistance (Nagpur, Maharashtra)**
   - Confirmation-protected **Call Ambulance – 108** (`tel:108`), primary family contact, family doctor call.
   - Interactive OpenStreetMap view of verified Nagpur hospitals (**AIIMS Nagpur**, **GMCH Nagpur**, **KIMS-Kingsway**, **Orange City Hospital**, **Wockhardt Hospitals**) with official public phone numbers and Google Maps directions.

5. **Role-Based Dashboards**
   - Family Coordinator (`anjali@carecircle.demo`) — *Your Family Care Overview*, Recharts analytics, task assignment, Care Intelligence, Daily Report CSV/Print export.
   - Elderly Resident (`rajesh@carecircle.demo`) — Ultra-simple dashboard, Demo SMS/OTP inbox, Check-in, Voice Assistant.
   - Neighbour (`amit@carecircle.demo`) — Assigned tasks only, zero medical access, zero OTP visibility.
   - Caregiver (`sunita@carecircle.demo`) — Assigned responsibilities and OTP verification requests.
   - Family Doctor (`meera@carecircle.demo`) — Appointments and consented clinical summary.
   - Administrator (`admin@carecircle.demo`) — Privacy & Audit Oversight.

   *Default password for all demo accounts:* `CareCircle@123`

---

## Running Locally

### 1. Backend (FastAPI + SQLite + LangGraph)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
API Docs: http://127.0.0.1:8000/docs

### 2. Frontend (React + Vite + TypeScript + Tailwind CSS)
```powershell
cd frontend
npm run dev
```
Web App: http://localhost:5173

---

## Installing as a Desktop App (PWA Shortcut)
1. Open **The Care Circle** in **Google Chrome** or **Microsoft Edge**.
2. Click the **Install App** icon in the address bar (or browser menu → *Apps* → *Install The Care Circle*).
3. Allow the desktop shortcut to be created.
4. Launch directly from your desktop in its own standalone window.

---

## Disclaimer
All patient, family, neighbour, caregiver, and doctor profiles are **fictional demo data** centered in **Nagpur, Maharashtra, India**. Simulated SMS OTP delivery and local appointment availability are clearly labelled in the interface. Indian emergency ambulance number **108** and hospital directory phone numbers are real public numbers.
