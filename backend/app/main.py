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
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response
from app.schemas import AnalyzeRequest, VerifyRequest, ChatRequest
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
    analyze_with_gemini
)
app = FastAPI(
    title="DEBUGNEX API",
    description="Intelligent, Context-Aware AI Debugging Platform",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "PUT"],
    allow_headers=["Content-Type"]
)
@app.on_event("startup")
def startup():
    initialize_database()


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
        "database": "SQLite"
    }



@app.post("/api/analyze")
async def analyze(request: AnalyzeRequest):
    try:
        # Step 1: Run the existing rule-based analyzer.
        result = analyze_content(
            request.content,
            request.language
        )
        # Step 2: Ask Gemini to improve the diagnosis.
        ai_result = await analyze_with_gemini(
            request.content,
            result,
            request.language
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

            ai_result["confidence"] = result["confidence"]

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
            request.content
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
async def analyze_project(file: UploadFile = File(...)):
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

            static_language = finding.get("language", "unknown")

            if static_language == "python":
                requested_language = "python"
            elif static_language in {"javascript", "typescript"}:
                requested_language = "javascript"
            else:
                continue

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

        return {
            "project_name": file.filename,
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
def history():
    return {
        "items": get_history()
    }


@app.post("/api/tests/generate")
def generate_analysis_tests(request: TestGenerationRequest):
    try:
        return generate_tests(
            error_type=request.error_type,
            language=request.language,
            corrected_code=request.corrected_code
        )
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Test generation failed."
        ) from error

@app.post("/api/verify")
def verify(request: VerifyRequest):
    try:
        return verify_fix(
            error_type=request.error_type,
            language=request.language,
            corrected_code=request.corrected_code
        )
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Verification failed."
        ) from error

@app.post("/api/chat")
async def debugging_chat(request: ChatRequest):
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
async def debugging_chat_stream(request: ChatRequest):

    conversation_id = request.conversation_id

    if conversation_id is None:
        conversation_id = create_conversation(
            title=request.message[:60]
        )
    else:
        existing_ids = {
            item["id"] for item in get_conversations()
        }
        if conversation_id not in existing_ids:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )
    save_chat_message(
        conversation_id,
        "user",
        request.message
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
                assistant_response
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
async def list_conversations():
    return get_conversations()


@app.post("/api/conversations")
async def new_conversation():
    conversation_id = create_conversation()
    return {"id": conversation_id, "title": "New conversation"}


@app.get("/api/conversations/{conversation_id}/messages")
async def conversation_messages(conversation_id: int):
    existing_ids = {
        item["id"] for item in get_conversations()
    }

    if conversation_id not in existing_ids:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )
    return get_chat_messages(conversation_id)
@app.delete("/api/conversations/{conversation_id}")
async def remove_conversation(conversation_id: int):
    deleted = delete_conversation(conversation_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )
    return {"message": "Conversation deleted successfully."}
@app.put("/api/conversations/{conversation_id}")
async def update_conversation_title(
    conversation_id: int,
    request: dict
):
    new_title = request.get("title", "").strip()

    if not new_title or len(new_title) > 100:
        raise HTTPException(
            status_code=400,
            detail="Title must contain between 1 and 100 characters."
        )
    renamed = rename_conversation(
        conversation_id,
        new_title
    )
    if not renamed:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )
    return {"message": "Conversation renamed successfully."}
@app.get("/api/analyses/{analysis_id}/report")
async def download_analysis_report(analysis_id: int):
    analysis = get_analysis_by_id(analysis_id)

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