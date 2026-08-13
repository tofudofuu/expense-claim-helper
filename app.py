import os
import openpyxl
import pymupdf
import streamlit as st
from datetime import datetime
from io import BytesIO
from PIL import Image
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

# Page Configuration
st.set_page_config(
    page_title="Expense Claim Helper 🐰",
    page_icon="🐰",
    layout="wide"
)

# Custom Styling (Light Yellow Outer, White Inner, Soft Pink Accent)
st.markdown("""
    <style>
    .main {
        background-color: #FFFDE7;
    }
    .stButton>button {
        background-color: #FFCDD2;
        color: #333333;
        font-weight: bold;
        border-radius: 8px;
        border: none;
    }
    .stButton>button:hover {
        background-color: #EF9A9A;
        color: #333333;
    }
    </style>
""", unsafe_allow_html=True)

# --- Pydantic Data Schemas ---
class CalendarEventData(BaseModel):
    event_date: str = Field(description="Date on calendar invite formatted as YYYY-MM-DD or DD/MM/YYYY")
    event_title: str = Field(description="Summary or title of calendar event")
    location: str = Field(default="", description="Location specified in calendar event")

class ReceiptProofData(BaseModel):
    amount: float = Field(default=0.0, description="Total monetary amount in RM extracted from receipt/pdf")
    distance_km: float = Field(default=0.0, description="Distance in KM extracted from Google Maps screenshot/pdf")

# --- Helper Functions ---
def load_uploaded_file_as_pil(uploaded_file) -> Image.Image:
    """Converts uploaded image or PDF Streamlit file into a PIL Image."""
    bytes_data = uploaded_file.read()
    filename = uploaded_file.name.lower()
    
    if filename.endswith(".pdf"):
        doc = pymupdf.open(stream=bytes_data, filetype="pdf")
        page = doc.load_page(0)
        pix = page.get_pixmap()
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        return img
    else:
        return Image.open(BytesIO(bytes_data))

def extract_calendar_event(api_key: str, file_obj) -> CalendarEventData:
    client = genai.Client(api_key=api_key)
    image = load_uploaded_file_as_pil(file_obj)

    prompt = (
        "Analyze this screenshot or PDF of a Google Calendar event invite:\n"
        "1. Extract event date (format DD/MM/YYYY or YYYY-MM-DD).\n"
        "2. Extract main Event Title (e.g. 'Coffee with DS Azharuddin').\n"
        "3. Extract exact Location if present (e.g. 'Luckin Coffee, IOI City Mall Putrajaya')."
    )

    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=[prompt, image],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=CalendarEventData,
        ),
    )
    return CalendarEventData.model_validate_json(response.text)

def extract_proof_data(api_key: str, file_obj, claim_type: str) -> ReceiptProofData:
    client = genai.Client(api_key=api_key)
    image = load_uploaded_file_as_pil(file_obj)

    prompt = f"Extract expense proof details for a '{claim_type}' claim in RM currency."
    if claim_type == "Mileage Claim":
        prompt += " Read total round-trip distance in KM from this Google Maps screenshot or PDF."

    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=[prompt, image],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ReceiptProofData,
        ),
    )
    return ReceiptProofData.model_validate_json(response.text)

def parse_date(date_str: str) -> datetime:
    date_str = str(date_str).strip()
    for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y"]:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    return datetime.now()

# --- Main App Interface ---
st.title("🐰 Expense Claim Helper 🐰")

# Sidebar: Config & API Settings
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.text_input("Gemini API Key", value="AQ.Ab8RN6JAk-d50CsaPW3G4Ip06RURiNl_iRwk3nuyKerDJPmfPg", type="password")
    st.markdown("---")
    st.info("Upload your target Excel template and calendar screenshots to generate claims automatically.")

# Excel File Uploader
excel_file = st.file_uploader("1. Select Target Excel File (.xlsx)", type=["xlsx"])

if excel_file:
    st.success(f"Selected Excel: {excel_file.name}")

st.markdown("### 2. Expense Events")

# Manage Dynamic Event Rows using Session State
if "event_count" not in st.session_state:
    st.session_state.event_count = 1

def add_event():
    st.session_state.event_count += 1

def remove_event():
    if st.session_state.event_count > 1:
        st.session_state.event_count -= 1

col_a, col_b = st.columns([1, 5])
with col_a:
    st.button("+ Add Event", on_click=add_event)
with col_b:
    if st.session_state.event_count > 1:
        st.button("- Remove Event", on_click=remove_event)

events_data = []

# Render Event Panels
for i in range(st.session_state.event_count):
    with st.container():
        st.markdown(f"#### Event #{i + 1}")
        col1, col2 = st.columns([1, 2])
        
        with col1:
            cal_file = st.file_uploader(f"Google Calendar (Img/PDF) #{i+1}", type=["png", "jpg", "jpeg", "pdf", "webp"], key=f"cal_{i}")
        
        with col2:
            st.write("**Select Claim Types to Generate:**")
            claim_types = ["Mileage Claim", "Toll Claim", "Parking Claim", "Entertainment Claim", "Refreshment Claim", "Miscellaneous"]
            
            selected_claims = []
            proof_files = {}
            
            for ctype in claim_types:
                chk = st.checkbox(ctype, key=f"chk_{i}_{ctype}", value=(ctype == "Mileage Claim"))
                if chk:
                    selected_claims.append(ctype)
                    label_str = "Upload Map (Img/PDF)" if ctype == "Mileage Claim" else f"Upload {ctype.split()[0]} Proof"
                    pf = st.file_uploader(label_str, type=["png", "jpg", "jpeg", "pdf", "webp"], key=f"proof_{i}_{ctype}")
                    if pf:
                        proof_files[ctype] = pf
                        
        events_data.append({
            "calendar": cal_file,
            "claims": selected_claims,
            "proofs": proof_files
        })
        st.markdown("---")

# Submit Button
if st.button("🚀 Process All & Write to Excel", type="primary"):
    if not api_key:
        st.error("Please enter a valid Gemini API Key.")
    elif not excel_file:
        st.error("Please upload an Excel file first.")
    else:
        # Validation
        valid = True
        for idx, ev in enumerate(events_data):
            if not ev["calendar"]:
                st.error(f"Event #{idx+1} is missing a Google Calendar screenshot!")
                valid = False
            elif not ev["claims"]:
                st.error(f"Event #{idx+1} must have at least one claim type checked!")
                valid = False
            else:
                for ctype in ev["claims"]:
                    if ctype not in ev["proofs"]:
                        st.error(f"Event #{idx+1} is missing proof attachment for '{ctype}'!")
                        valid = False

        if valid:
            with st.spinner("Processing files via Gemini AI and preparing your Excel claim sheet..."):
                try:
                    wb = openpyxl.load_workbook(excel_file)
                    sheet = wb["1st Page"] if "1st Page" in wb.sheetnames else wb.active
                    target_row = 25
                    summary_logs = []

                    for idx, ev in enumerate(events_data):
                        # Scan Calendar
                        cal_info = extract_calendar_event(api_key, ev["calendar"])
                        date_obj = parse_date(cal_info.event_date)
                        location = cal_info.location if cal_info.location else "Location"
                        title = cal_info.event_title if cal_info.event_title else "Meeting"

                        for ctype in ev["claims"]:
                            proof_file = ev["proofs"][ctype]
                            proof_info = extract_proof_data(api_key, proof_file, ctype)

                            while sheet[f"A{target_row}"].value is not None and target_row < 38:
                                target_row += 1

                            if target_row >= 38:
                                raise ValueError("The claim sheet table capacity is full (max row 37)!")

                            if ctype == "Mileage Claim":
                                dist_km = proof_info.distance_km
                                amount = round(dist_km * 0.80, 2)
                                description = f"Mileage Claim - Sidec PFCC to {location} to Sidec PFCC for {title} ({dist_km}KM x RM0.80)"
                                col = "D"
                            elif ctype in ["Toll Claim", "Parking Claim"]:
                                amount = proof_info.amount
                                description = f"{ctype} - Sidec PFCC to {location} to Sidec PFCC for {title}"
                                col = "D"
                            elif ctype == "Entertainment Claim":
                                amount = proof_info.amount
                                description = f"Entertainment Claim - {location} - {title}"
                                col = "E"
                            elif ctype == "Refreshment Claim":
                                amount = proof_info.amount
                                description = f"Refreshment Claim - {location} - {title}"
                                col = "F"
                            else:  # Miscellaneous
                                amount = proof_info.amount
                                description = f"{location} - {title}"
                                col = "G"

                            sheet[f"A{target_row}"] = date_obj
                            sheet[f"A{target_row}"].number_format = 'DD/MM/YYYY'
                            sheet[f"B{target_row}"] = description
                            sheet[f"{col}{target_row}"] = amount

                            summary_logs.append(f"• **Row {target_row}**: [{date_obj.strftime('%d/%m/%Y')}] {description} | **RM {amount:.2f}**")
                            target_row += 1

                    # Save modified workbook into memory buffer
                    output_buffer = BytesIO()
                    wb.save(output_buffer)
                    output_buffer.seek(0)

                    st.balloons()
                    st.success(f"Successfully generated {len(summary_logs)} line item(s)!")
                    st.markdown("\n".join(summary_logs))

                    # Download button for updated Excel
                    st.download_button(
                        label="📥 Download Updated Excel File",
                        data=output_buffer,
                        file_name=f"Updated_{excel_file.name}",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )

                except Exception as e:
                    st.error(f"Processing error: {str(e)}")