import os
import json
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Preformatted,
    Table,
    TableStyle,
)
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response
from app.schemas import (
    AnalyzeRequest,
    VerifyRequest,
    ChatRequest,
    RegisterRequest,
    LoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.database import (
    initialize_database,
    save_analysis,
    get_history,
    create_conversation,
    save_chat_message,
    get_conversations,
    get_chat_messages,
    delete_conversation,
    rename_conversation,
    get_analysis_by_id,
    IntegrityError,
)
from app.database import (
    create_user,
    get_user_by_email,
    get_user_by_id,
    save_password_reset_otp,
    get_password_reset_otp,
    increment_password_reset_attempts,
    delete_password_reset_otp,
    update_user_password,
)
from app.services.email_service import send_password_reset_otp
from app.services.auth_service import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    hash_password_reset_otp,
)
from app.services.analyzer import analyze_content
from app.services.project_analyzer import (
    analyze_project_archive,
    get_related_project_context
)
from app.services.verification import verify_fix
from app.schemas import TestGenerationRequest
from app.services.test_generator import generate_tests
from app.services.gemini_service import (
    chat_with_gemini,
    stream_chat_with_gemini,
    analyze_with_gemini,
    generate_tests_with_gemini
)
app = FastAPI(
    title="DEBUGNEX API",
    description="Intelligent, Context-Aware AI Debugging Platform",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "DEBUGNEX_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "PUT"],
    allow_headers=["Content-Type", "Authorization"]
)
@app.on_event("startup")
def startup():
    initialize_database()


@app.post("/api/auth/register")
def register(request: RegisterRequest):
    import re

    email = request.email.strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")

    if len(request.name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Enter your name.")

    try:
        password_hash = hash_password(request.password)
        user_id = create_user(
            request.name.strip(),
            email,
            password_hash
        )
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    user = get_user_by_id(user_id)
    token = create_access_token(user_id, email)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }


@app.post("/api/auth/login")
def login(request: LoginRequest):
    email = request.email.strip().lower()
    user = get_user_by_email(email)

    if not user or not verify_password(
        request.password,
        user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password."
        )

    token = create_access_token(user["id"], user["email"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"]
        }
    }


@app.post("/api/auth/forgot-password")
def forgot_password(request: ForgotPasswordRequest):
    from datetime import datetime, timedelta, timezone
    import re
    import secrets

    email = request.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")

    # Return the same response for unknown accounts to avoid email enumeration.
    generic_response = {
        "message": "If an account exists for this email, a reset code will be sent."
    }

    smtp_ready = all(os.getenv(key, "").strip() for key in (
        "SMTP_USERNAME", "SMTP_PASSWORD"
    ))
    if not smtp_ready:
        raise HTTPException(
            status_code=503,
            detail="Password reset email is not configured on the server."
        )

    user = get_user_by_email(email)
    if not user:
        return generic_response

    now = datetime.now(timezone.utc)
    previous = get_password_reset_otp(email)
    if previous:
        try:
            previous_created = datetime.fromisoformat(previous["created_at"])
            if previous_created.tzinfo is None:
                previous_created = previous_created.replace(tzinfo=timezone.utc)
            if now - previous_created < timedelta(seconds=60):
                return generic_response
        except (TypeError, ValueError):
            pass

    otp = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = (now + timedelta(minutes=10)).isoformat()
    created_at = now.isoformat()
    otp_hash = hash_password_reset_otp(email, otp)

    save_password_reset_otp(email, otp_hash, expires_at, created_at)
    try:
        send_password_reset_otp(email, otp)
    except Exception as error:
        delete_password_reset_otp(email)
        raise HTTPException(
            status_code=503,
            detail="Unable to send the reset email. Check the server email configuration."
        ) from error

    return generic_response


@app.post("/api/auth/reset-password")
def reset_password(request: ResetPasswordRequest):
    from datetime import datetime, timezone
    import hmac
    import re

    email = request.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")

    record = get_password_reset_otp(email)
    if not record:
        raise HTTPException(
            status_code=400,
            detail="The reset code is invalid or expired. Request a new code."
        )

    if record["attempts"] >= 5:
        delete_password_reset_otp(email)
        raise HTTPException(
            status_code=429,
            detail="Too many incorrect attempts. Request a new reset code."
        )

    try:
        expires_at = datetime.fromisoformat(record["expires_at"])
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        delete_password_reset_otp(email)
        raise HTTPException(status_code=400, detail="The reset code is invalid.")

    if datetime.now(timezone.utc) >= expires_at:
        delete_password_reset_otp(email)
        raise HTTPException(
            status_code=400,
            detail="The reset code has expired. Request a new code."
        )

    increment_password_reset_attempts(email)
    supplied_hash = hash_password_reset_otp(email, request.otp)
    if not hmac.compare_digest(supplied_hash, record["otp_hash"]):
        latest = get_password_reset_otp(email)
        if latest and latest["attempts"] >= 5:
            delete_password_reset_otp(email)
        raise HTTPException(status_code=400, detail="The reset code is incorrect.")

    password_hash = hash_password(request.new_password)
    if not update_user_password(email, password_hash):
        delete_password_reset_otp(email)
        raise HTTPException(status_code=404, detail="Account not found.")

    delete_password_reset_otp(email)
    return {"message": "Password updated successfully. You can now sign in."}


@app.get("/api/auth/me")
def get_my_account(current_user: dict = Depends(get_current_user)):
    return current_user

@app.get("/")
def root():
    return {
        "name": "DEBUGNEX",
        "message": "Debugging engine is running."
    }


@app.get("/api/health")
def health():
    return {
        "status": "online",
        "service": "DEBUGNEX API",
        "engine": "rule-based",
        "database": "PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite"
    }



@app.post("/api/analyze")
async def analyze(
    request: AnalyzeRequest,
    current_user: dict = Depends(get_current_user)
):
    try:
        # Step 1: Run the existing rule-based analyzer.
        result = analyze_content(
            request.content,
            request.language
        )

        # Step 2: Use the actual detected language for Gemini.
        detected_language = result.get("language") or request.language

        # Step 3: Ask Gemini to improve the diagnosis.
        ai_result = await analyze_with_gemini(
            request.content,
            result,
            detected_language
        )
        # Step 3: Merge Gemini diagnosis without losing
        # source locations extracted from actual tracebacks.
        if ai_result is not None:
            location_fields = {
                "error_line": result.get("error_line"),
                "file_path": result.get("file_path"),
                "source_context": result.get("source_context"),
                "location_confidence": result.get("location_confidence", 0)
            }

            ai_result["static_confidence"] = result.get("confidence", 0)

            result = {
                **result,
                **ai_result,
                **location_fields,
                "engine": "hybrid-gemini"
            }
        else:
            result["engine"] = "rule-based (Gemini unavailable)"


        # Step 4: Save the final analysis.
        analysis_id = save_analysis(
            request.project_name,
            result,
            request.content,
            current_user["id"]
        )
        return {
            "id": analysis_id,
            **result
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Analysis failed. Check the backend logs."
        ) from error




@app.post("/api/analyze-project")
async def analyze_project(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP project archive."
        )

    try:
        archive_bytes = await file.read(10 * 1024 * 1024 + 1)

        if len(archive_bytes) > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail="ZIP file exceeds the 10 MB upload limit."
            )

        result = analyze_project_archive(archive_bytes)

        # Keep extracted source files and flow evidence internal.
        file_contents = result.pop("_file_contents", {})
        function_flow_map = result.pop("_function_flow_map", {})
        value_flow_map = result.pop("_value_flow_map", {})

        dependency_map = result.get("dependency_map", {})

        # Limit Gemini calls to the first five findings.
        ai_analyzed_count = 0

        for finding in result.get("findings", [])[:5]:
            file_path = finding.get("file_path")

            if not file_path or file_path not in file_contents:
                continue

            source_content = file_contents[file_path]
            related_flows = [
                  flow
                  for flow in function_flow_map.get(
                      "cross_file_calls", []
                  )
                  if (
                      flow.get("source_file") == file_path
                      or flow.get("target_file") == file_path
                  )
              ][:30]
            related_value_flows = [
                flow
                for flow in value_flow_map.get("value_flows", [])
                if (
                    flow.get("source_file") == file_path
                    or flow.get("target_file") == file_path
                )
            ][:30]
            related_files = get_related_project_context(
                file_path,
                file_contents,
                dependency_map
            )

            static_language = str(
                finding.get("language") or "unknown"
            ).strip().lower()

            language_aliases = {
                "py": "python",
                "js": "javascript",
                "jsx": "javascript",
                "ts": "typescript",
                "tsx": "typescript",
                "cpp": "c++",
                "csharp": "c#",
            }

            requested_language = language_aliases.get(
                static_language, static_language
            )

            if requested_language in {"", "unknown"}:
                requested_language = "auto"

            ai_result = await analyze_with_gemini(
                source_content,
                finding,
                requested_language,
                project_context={
                    "related_files": related_files,
                    "function_flow": related_flows,
                    "value_flow": related_value_flows
                }
              )

            if ai_result is not None:
                # Preserve confirmed static-analysis evidence.
                preserved_fields = {
                    key: finding.get(key)
                    for key in (
                        "file_path",
                        "error_line",
                        "source_context",
                        "confidence"
                    )
                    if key in finding
                }

                finding.update(ai_result)
                finding.update(preserved_fields)

                finding["engine"] = "hybrid-gemini"
                finding["related_files_count"] = len(related_files)

                ai_analyzed_count += 1


        result["ai_analyzed_findings"] = ai_analyzed_count

        # Save every detected project finding to user history.
        saved_analysis_ids = []

        for finding in result.get("findings", []):
            root_cause = finding.get(
                "root_cause",
                "Issue detected by static project analysis."
            )

            history_result = {
                "language": finding.get("language", "unknown"),
                "error_type": finding.get("error_type", "Unknown"),
                "severity": finding.get("severity", "medium"),
                "root_cause": root_cause,
                "explanation": finding.get("explanation") or root_cause,
                "suggested_fix": finding.get("suggested_fix", ""),
                "corrected_code": finding.get("corrected_code"),
                "confidence": finding.get("confidence", 0),
                "engine": finding.get("engine", "static-project-analysis"),
                "error_line": finding.get("error_line"),
                "file_path": finding.get("file_path"),
                "source_context": finding.get("source_context"),
                "location_confidence": finding.get("location_confidence", 0),
            }

            analysis_id = save_analysis(
                file.filename,
                history_result,
                file_contents.get(finding.get("file_path"), ""),
                current_user["id"]
            )

            saved_analysis_ids.append(analysis_id)

        return {
            "project_name": file.filename,
            "saved_analysis_ids": saved_analysis_ids,
            **result
        }


    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Project analysis failed. Check backend logs."
        ) from error

    finally:
        await file.close()




@app.get("/api/history")
def history(current_user: dict = Depends(get_current_user)):
    return {
        "items": get_history(current_user["id"])
    }


@app.post("/api/tests/generate")
async def generate_analysis_tests(
    request: TestGenerationRequest,
    current_user: dict = Depends(get_current_user)
):
    try:
        result = generate_tests(
            error_type=request.error_type,
            language=request.language,
            corrected_code=request.corrected_code,
            original_code=request.original_code
        )

        ai_result = await generate_tests_with_gemini(
            error_type=request.error_type,
            language=request.language,
            corrected_code=request.corrected_code,
            original_code=request.original_code
        )

        if ai_result is not None:
            return {**result, **ai_result}

        result["engine"] = "rule-based (Gemini unavailable)"
        result["ai_assisted"] = False
        return result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Test generation failed."
        ) from error

@app.post("/api/verify")
def verify(
    request: VerifyRequest,
    current_user: dict = Depends(get_current_user)
):
    try:
        return verify_fix(
            error_type=request.error_type,
            language=request.language,
            original_code=request.original_code,
            corrected_code=request.corrected_code
        )
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Verification failed."
        ) from error

@app.post("/api/chat")
async def debugging_chat(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):
    try:
        return await chat_with_gemini(request)

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Debugging chat failed. Check the backend logs."
        ) from error



@app.post("/api/chat/stream")
async def debugging_chat_stream(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["id"]
    conversation_id = request.conversation_id

    if conversation_id is None:
        conversation_id = create_conversation(
            user_id,
            title=request.message[:60]
        )
    else:
        existing_ids = {
            item["id"] for item in get_conversations(user_id)
        }
        if conversation_id not in existing_ids:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

    save_chat_message(
        conversation_id,
        "user",
        request.message,
        user_id
    )

    async def generate():
        yield (
            "data: " +
            json.dumps({"conversation_id": conversation_id}) +
            "\n\n"
        )

        assistant_response = ""
        buffer = ""

        async for chunk in stream_chat_with_gemini(request):
            yield chunk
            buffer += chunk

            while "\n\n" in buffer:
                event, buffer = buffer.split("\n\n", 1)

                for line in event.splitlines():
                    if line.startswith("data:"):
                        try:
                            data = json.loads(line[5:].strip())
                            assistant_response += data.get("text", "")
                        except json.JSONDecodeError:
                            pass

        if buffer.strip():
            for line in buffer.splitlines():
                if line.startswith("data:"):
                    try:
                        data = json.loads(line[5:].strip())
                        assistant_response += data.get("text", "")
                    except json.JSONDecodeError:
                        pass

        if assistant_response.strip():
            save_chat_message(
                conversation_id,
                "assistant",
                assistant_response,
                user_id
            )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@app.get("/api/conversations")
async def list_conversations(
    current_user: dict = Depends(get_current_user)
):
    return get_conversations(current_user["id"])


@app.post("/api/conversations")
async def new_conversation(
    current_user: dict = Depends(get_current_user)
):
    conversation_id = create_conversation(current_user["id"])
    return {"id": conversation_id, "title": "New conversation"}


@app.get("/api/conversations/{conversation_id}/messages")
async def conversation_messages(
    conversation_id: int,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["id"]
    existing_ids = {
        item["id"] for item in get_conversations(user_id)
    }

    if conversation_id not in existing_ids:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return get_chat_messages(conversation_id, user_id)


@app.delete("/api/conversations/{conversation_id}")
async def remove_conversation(
    conversation_id: int,
    current_user: dict = Depends(get_current_user)
):
    deleted = delete_conversation(
        conversation_id,
        current_user["id"]
    )

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return {"message": "Conversation deleted successfully."}


@app.put("/api/conversations/{conversation_id}")
async def update_conversation_title(
    conversation_id: int,
    request: dict,
    current_user: dict = Depends(get_current_user)
):
    new_title = request.get("title", "").strip()

    if not new_title or len(new_title) > 100:
        raise HTTPException(
            status_code=400,
            detail="Title must contain between 1 and 100 characters."
        )

    renamed = rename_conversation(
        conversation_id,
        new_title,
        current_user["id"]
    )

    if not renamed:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return {"message": "Conversation renamed successfully."}

@app.get("/api/analyses/{analysis_id}/report")
async def download_analysis_report(
    analysis_id: int,
    current_user: dict = Depends(get_current_user)
):
    analysis = get_analysis_by_id(
        analysis_id,
        current_user["id"]
    )

    if not analysis:
        raise HTTPException(
            status_code=404,
            detail="Analysis not found."
        )
    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#242922"),
        spaceAfter=8,
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#D66A3A"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = styles["BodyText"]

    code_style = styles["Code"]

    story = []

    story.append(Paragraph("DEBUGNEX", title_style))
    story.append(Paragraph("AI Debugging Analysis Report", styles["Heading2"]))
    story.append(Spacer(1, 12))

    details = [
        ["Project", str(analysis["project_name"])],
        ["Language", str(analysis["language"])],
        ["Error Type", str(analysis["error_type"])],
        ["Severity", str(analysis["severity"])],
        ["Confidence", f'{analysis["confidence"]}%'],
        ["Analysis Engine", str(analysis["engine"])],
        ["Created At", str(analysis["created_at"])],
    ]

    table = Table(details, colWidths=[40 * mm, 125 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1EBDD")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#242922")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8D2C7")),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    story.append(table)

    # Diagnostic source location
    story.append(Paragraph("Diagnostic Location", heading_style))

    location_details = [
        ["Affected File", str(analysis.get("file_path") or "Not identified")],
        [
            "Error Line",
            str(analysis.get("error_line") or "Not identified")
        ],
        [
            "Location Confidence",
            f'{analysis.get("location_confidence") or 0}%'
        ],
    ]

    location_table = Table(
        location_details,
        colWidths=[40 * mm, 125 * mm]
    )
    location_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1EBDD")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#242922")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8D2C7")),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    story.append(location_table)

    if analysis.get("source_context"):
        story.append(Paragraph("Source Context", heading_style))
        story.append(Preformatted(
            str(analysis["source_context"]),
            code_style
        ))

    sections = [
        ("Root Cause", analysis["root_cause"]),
        ("Explanation", analysis["explanation"]),
        ("Suggested Fix", analysis["suggested_fix"]),
    ]

    for heading, content in sections:
        story.append(Paragraph(escape(heading), heading_style))
        story.append(Paragraph(
            escape(str(content)).replace("\n", "<br/>"),
            body_style
        ))

    story.append(Paragraph("Original Code / Error", heading_style))
    story.append(Preformatted(
        str(analysis["original_content"]),
        code_style
    ))

    if analysis.get("corrected_code"):
        story.append(Paragraph("Corrected Code", heading_style))
        story.append(Preformatted(
            str(analysis["corrected_code"]),
            code_style
        ))

    document.build(story)

    pdf_bytes = buffer.getvalue()
    buffer.close()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="DEBUGNEX_Report_{analysis_id}.pdf"'
            )
        }
    )
