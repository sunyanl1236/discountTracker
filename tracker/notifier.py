import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import date


def _smtp_send(to: str, subject: str, body_html: str, body_text: str) -> None:
    gmail_user = os.environ["GMAIL_USER"]
    gmail_pass = os.environ["GMAIL_APP_PASSWORD"]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = to
    msg.attach(MIMEText(body_text, "plain"))
    msg.attach(MIMEText(body_html, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_pass)
        server.sendmail(gmail_user, to, msg.as_string())


def send_price_drop(to: str, name: str, url: str, old_price: float, new_price: float) -> None:
    saved = old_price - new_price
    pct = (saved / old_price) * 100
    subject = f"Price Drop: {name}"

    text = (
        f"{name} dropped in price!\n\n"
        f"Was:    ${old_price:.2f}\n"
        f"Now:    ${new_price:.2f}\n"
        f"Saved:  ${saved:.2f} ({pct:.0f}% off)\n\n"
        f"View product: {url}\n"
    )
    html = f"""
<html><body style="font-family:sans-serif;color:#222;">
  <h2 style="color:#e53e3e;">Price Drop: {name}</h2>
  <table style="border-collapse:collapse;">
    <tr><td style="padding:4px 12px 4px 0;color:#888;">Was</td>
        <td style="padding:4px 0;text-decoration:line-through;">${old_price:.2f}</td></tr>
    <tr><td style="padding:4px 12px 4px 0;color:#888;">Now</td>
        <td style="padding:4px 0;font-size:1.4em;font-weight:bold;color:#276749;">${new_price:.2f}</td></tr>
    <tr><td style="padding:4px 12px 4px 0;color:#888;">Saved</td>
        <td style="padding:4px 0;">${saved:.2f} ({pct:.0f}% off)</td></tr>
  </table>
  <br>
  <a href="{url}" style="display:inline-block;padding:10px 20px;background:#276749;color:#fff;
     text-decoration:none;border-radius:4px;">View Product &rarr;</a>
</body></html>"""

    _smtp_send(to, subject, html, text)
    print(f"  [notify] price-drop email sent to {to}")


def send_digest(to: str, tracker_name: str, tracker_type: str, items: list[dict], dry_run: bool = False) -> None:
    if not items:
        return

    today = date.today().isoformat()
    label = "New Sale Items" if tracker_type == "sale_finder" else "New Arrivals"
    subject = f"{len(items)} {label} — {tracker_name} ({today})"

    text_lines = [f"{subject}\n"]
    for item in items:
        price_str = f"${item['price']:.2f}" if item.get("price") else "See site"
        text_lines.append(f"- {item['name']} | {price_str} | {item['url']}")
    text = "\n".join(text_lines)

    cards_html = ""
    for item in items:
        price_str = f"${item['price']:.2f}" if item.get("price") else "See site"
        img = item.get("image_url", "")
        img_tag = (
            f'<img src="{img}" width="160" height="200" style="object-fit:cover;display:block;border-radius:4px;">'
            if img else
            '<div style="width:160px;height:200px;background:#eee;border-radius:4px;"></div>'
        )
        cards_html += f"""
      <td style="padding:12px;vertical-align:top;text-align:center;width:180px;">
        <a href="{item['url']}" style="text-decoration:none;color:#222;">
          {img_tag}
          <div style="margin-top:8px;font-size:.85em;line-height:1.3;">{item['name'][:60]}</div>
          <div style="margin-top:4px;font-weight:bold;color:#276749;">{price_str}</div>
          <div style="margin-top:8px;">
            <span style="display:inline-block;padding:5px 12px;background:#276749;color:#fff;
              border-radius:4px;font-size:.8em;">View Item &rarr;</span>
          </div>
        </a>
      </td>"""

    # Group cards into rows of 3
    rows_html = ""
    card_list = cards_html.split('<td style="padding:12px')[1:]
    for i in range(0, len(card_list), 3):
        chunk = "".join('<td style="padding:12px' + c for c in card_list[i:i+3])
        rows_html += f"<tr>{chunk}</tr>"

    html = f"""
<html><body style="font-family:sans-serif;color:#222;max-width:640px;margin:auto;">
  <h2 style="color:#2d3748;">{label}: {tracker_name}</h2>
  <p style="color:#888;">{today} &mdash; {len(items)} item{"s" if len(items) != 1 else ""}</p>
  <table style="border-collapse:collapse;">
    {rows_html}
  </table>
</body></html>"""

    if dry_run:
        print(f"  [notify] DRY RUN — would send digest ({len(items)} items) to {to}")
        print(f"    Subject: {subject}")
        return

    _smtp_send(to, subject, html, text)
    print(f"  [notify] digest email sent to {to} ({len(items)} items)")
