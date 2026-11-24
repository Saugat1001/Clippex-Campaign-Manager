import io
import csv

def generate_csv(records: list) -> io.BytesIO:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Season", "Submitted At", "Clipper ID", "Clipper Name", "Platform", "URL", "Status", "Reviewed By", "Reviewed At", "Reject Reason", "Views at Submit", "Views at Accept", "Current Views", "Views Updated At", "Views Status"])
    for r in records:
        writer.writerow([
            r['id'],
            r.get('season') or 1,
            r['created_at'].isoformat() if r['created_at'] else '',
            r['user_id'],
            r['user_name'] or '',
            r['platform'],
            r['url'],
            r['status'],
            r['reviewed_by'] or '',
            r['reviewed_at'].isoformat() if r['reviewed_at'] else '',
            r['reject_reason'] or '',
            r.get('views_at_submit', ''),
            r.get('views_at_accept', ''),
            r.get('current_views', ''),
            r['views_updated_at'].isoformat() if r.get('views_updated_at') else '',
            r.get('views_status', '')
        ])
    return io.BytesIO(output.getvalue().encode('utf-8'))

def generate_xlsx(records: list) -> io.BytesIO:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Submissions"
    
    headers = ["ID", "Season", "Submitted At", "Clipper ID", "Clipper Name", "Platform", "URL", "Status", "Reviewed By", "Reviewed At", "Reject Reason", "Views at Submit", "Views at Accept", "Current Views", "Views Updated At", "Views Status"]
    ws.append(headers)
    
    for r in records:
        ws.append([
            r['id'],
            r.get('season') or 1,
            r['created_at'].replace(tzinfo=None) if r['created_at'] else None,
            str(r['user_id']),
            r['user_name'] or '',
            r['platform'],
            r['url'],
            r['status'],
            str(r['reviewed_by']) if r['reviewed_by'] else '',
            r['reviewed_at'].replace(tzinfo=None) if r['reviewed_at'] else None,
            r['reject_reason'] or '',
            r.get('views_at_submit', ''),
            r.get('views_at_accept', ''),
            r.get('current_views', ''),
            r['views_updated_at'].replace(tzinfo=None) if r.get('views_updated_at') else None,
            r.get('views_status', '')
        ])
        
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output

def generate_pdf(records: list) -> io.BytesIO:
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from reportlab.lib import colors

    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(letter))
    
    headers = ["ID", "Season", "Date", "Clipper", "Platform", "URL", "Status", "Views", "Reason"]
    data = [headers]
    
    for r in records:
        views = str(r.get('current_views', 'N/A'))
        if r.get('views_status') in ('failed', 'unavailable') and r.get('current_views') is not None:
            views += " (last known)"
        elif r.get('current_views') is None:
            views = "N/A"
            
        data.append([
            str(r['id']),
            f"S{r.get('season') or 1}",
            r['created_at'].strftime('%Y-%m-%d') if r['created_at'] else '',
            (r['user_name'] or str(r['user_id']))[:15],
            r['platform'],
            r['url'][:30] + '...' if len(r['url']) > 30 else r['url'],
            r['status'],
            views,
            (r['reject_reason'] or '')[:20]
        ])
        
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.whitesmoke),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    
    doc.build([table])
    output.seek(0)
    return output
