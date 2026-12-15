"""Safe static private report rendering, no external dependencies."""
from html import escape
from collections import Counter
from .engineering import SEGMENTS

def write_reports(report,out):
    title="Weekly Product & Technology Digest"
    period=report["week_start"]+" to "+report["week_end"]
    findings=report["findings"]
    counts=Counter(x["company"] for x in findings)
    summary=f'{len(findings)} model-reviewed findings across {len(counts)} organizations; {len(report["companies_attempted"])} attempted; {len(report["errors"])} errors. Status: {report["execution_status"]}.'
    lines=[f"# {title}",period,"",report["notice"],"", "## Executive summary",summary,""]
    body=[f"<h1>{escape(title)}</h1><p>{escape(period)}</p><p>{escape(report['notice'])}</p><h2>Executive summary</h2><p>{escape(summary)}</p>"]
    metrics=report.get("claim_metrics",{})
    if "unique_developments" in metrics:
        row=f'Raw findings: {metrics.get("raw_findings",0)}; unique developments: {metrics["unique_developments"]}; consolidated findings: {metrics.get("consolidated_findings",0)}.'
        lines.extend([row,""]);body.append("<p>"+escape(row)+"</p>")
    quality=report.get("qualification_metrics")
    if quality:
        row=f'Qualification: {quality["qualified"]} qualified; {quality["held"]} held for review; {quality["cross_source_duplicates"]} duplicate sources retained in private audit.'
        lines.extend([row,""]);body.append("<p>"+escape(row)+"</p>")
    for seg in SEGMENTS:
        lines.extend(["## "+seg,""]); body.append("<h2>"+escape(seg)+"</h2>")
        for x in findings:
            if x["segment"]!=seg: continue
            label=x["company"]+" — "+x["title"]
            fields=[("Date",x["published_at"]),("Maturity",x["maturity"] if x.get("intelligence_type")!="engineering" else "Not applicable — engineering research"),("What changed",x["summary"]),("Architect perspective",x["architecture"]),("Owner perspective",x["owner_value"]),("Source",x["source_url"])]
            if x.get("qualification"):
                fields.append(("Development type",x["qualification"]["kind"]))
                fields.append(("Novelty evidence"," | ".join(a["quote"]+" ["+a["claim_id"]+" / "+a["span_id"]+"]" for a in x["qualification"]["anchors"])))
            for insight in x.get("strategic_insights",{}).values():
                fields.append((insight["label"],insight["text"]+" ["+", ".join(insight["claim_ids"])+"]"))
            if x.get("corroborating_sources"):
                fields.append(("Additional sources",", ".join(a["source_url"] for a in x["corroborating_sources"])))
            if x.get("development_id"): fields.append(("Development ID",x["development_id"]))
            if len(x.get("consolidated_group_ids",[]))>1: fields.append(("Consolidated source groups",", ".join(x["consolidated_group_ids"])))
            if x.get("technology_topics"): fields.append(("Technology topics",", ".join(x["technology_topics"])))
            if x.get("pipeline")=="evidence_first":
                fields.extend([("Documentation depth",x["documentation_depth"]),("Verified facts"," | ".join(c["claim_id"]+": "+c["text"] for c in x["verified_claims"] if c["kind"]!="potential_value")),("Qualified interpretations"," | ".join(c["claim_id"]+": "+c["text"] for c in x["verified_claims"] if c["kind"]=="potential_value") or "None"),("Evidence references"," | ".join(c["claim_id"]+": "+", ".join(c["span_ids"]) for c in x["verified_claims"]))])
            lines.extend(["### "+label]+[k+": "+v for k,v in fields]+[""])
            body.append("<article><h3>"+escape(label)+"</h3>"+"".join("<p><strong>"+escape(k)+":</strong> "+escape(v)+"</p>" for k,v in fields)+"</article>")
    if report.get("extraction_coverage"):
        lines.extend(["## Record-level extraction coverage",""]);body.append("<h2>Record-level extraction coverage</h2>")
        for event in report["extraction_coverage"]:
            for x in event["records"]:
                row=x["source_url"]+" | "+x["status"]+" | "+str(x["attempts"])+" attempts"
                lines.append("- "+row);body.append("<p>"+escape(row)+"</p>")
    if report.get("evidence_coverage"):
        lines.extend(["## Engineering evidence coverage",""]); body.append("<h2>Engineering evidence coverage</h2>")
        for x in report["evidence_coverage"]:
            row=x["company"]+" | "+x["status"]+" | "+str(x["parsed_articles"])+"/"+str(x["attempted_articles"])+" articles parsed"
            lines.append("- "+row);body.append("<p>"+escape(row)+"</p>")
    lines.extend(["## Source coverage",""]); body.append("<h2>Source coverage</h2><ul>")
    for h in report["coverage"]:
        row=h["company"]+" | "+h["status"]+" | "+h["url"]
        lines.append("- "+row); body.append("<li>"+escape(row)+"</li>")
    body.append("</ul>")
    if not findings:
        lines.append("No qualifying findings; review coverage and rejected findings.")
        body.append("<p>No qualifying findings; review coverage and rejected findings.</p>")
    (out/"weekly-digest.md").write_text("\n".join(lines))
    (out/"weekly-digest.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'+escape(title)+'</title><style>body{max-width:900px;margin:40px auto;padding:20px;font:16px/1.6 system-ui;color:#172b3d}h1,h2{color:#123b56}article{border:1px solid #ccd8df;border-radius:8px;padding:20px;margin:16px 0}li{overflow-wrap:anywhere}</style>'+''.join(body)+'</html>')
