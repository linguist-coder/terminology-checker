"""Build the standalone terminology examples in data/ beside this script."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.shared import Pt
from fpdf import FPDF


DATA = Path(__file__).resolve().parent / "data"
STAMP = datetime(2020, 1, 1, tzinfo=timezone.utc)


def page():
    pdf = FPDF(unit="pt", format=(468, 576))
    pdf.set_creation_date(STAMP)
    pdf.set_auto_page_break(False)
    pdf.core_fonts_encoding = "cp1252"
    pdf.add_page()
    return pdf


def line(pdf, x, y, size, text, style=""):
    """Coordinates in points from top left, y at the text baseline."""
    pdf.set_font("Helvetica", style, size)
    end = x + pdf.get_string_width(text)
    assert 0 <= x < end <= pdf.w and size <= y <= pdf.h, text
    pdf.text(x, y, text)
    return end


def justified(pdf, x, y, size, text, width):
    pdf.set_font("Helvetica", "", size)
    words = text.split()
    gap = (width - sum(pdf.get_string_width(w) for w in words)) / (len(words) - 1)
    assert gap >= pdf.get_string_width(" ")
    for word in words:
        x = line(pdf, x, y, size, word) + gap


def plain(name, *lines, eol="\n"):
    (DATA / name).write_bytes((eol.join(lines) + eol).encode("utf-8"))


def word_doc():
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.core_properties.created = doc.core_properties.modified = STAMP
    return doc


def manual(paragraph, first, second):
    paragraph.add_run(first).add_break()
    paragraph.add_run(second)


def save_word(doc, name):
    # Give the ZIP entries fixed timestamps too.
    buf = BytesIO()
    doc.save(buf)
    with ZipFile(buf) as src, ZipFile(DATA / name, "w") as dest:
        for part in src.namelist():
            info = ZipInfo(part, STAMP.timetuple()[:6])
            dest.writestr(info, src.read(part), compress_type=ZIP_DEFLATED)


def find_cases():
    p = page()
    line(p, 54, 72, 12, "Save a local copy of the configuration file prior")
    line(p, 54, 88, 12, "to installing the update. Keep the copy until")
    line(p, 54, 104, 12, "all of the workstations have restarted.")
    p.output(DATA / "01_ragged.pdf")

    p = page()
    justified(p, 54, 72, 12, "Pause the print queue on the main server in", 243)
    justified(p, 54, 88, 12, "order to install the new driver without losing", 243)
    line(p, 54, 104, 12, "any jobs that are waiting for paper.")
    p.output(DATA / "02_justified.pdf")

    p = page()
    line(p, 54, 72, 12, "The printer will resume the current job as")
    line(p, 54, 88, 12, "soon as you close the front cover.")
    p.output(DATA / "03_after_first.pdf")

    p = page()
    line(p, 54, 72, 12, "The printer will resume the current job as soon")
    line(p, 54, 88, 12, "as you close the front cover.")
    p.output(DATA / "04_after_second.pdf")

    p = page()
    p.rect(48, 57, 50, 87)
    line(p, 54, 72, 12, "Exit as")
    line(p, 54, 88, 12, "soon")
    line(p, 54, 104, 12, "as the")
    line(p, 54, 120, 12, "copy")
    line(p, 54, 136, 12, "ends.")
    p.output(DATA / "05_three_lines.pdf")

    p = page()
    line(p, 54, 72, 12, "The new driver lets both workstations utili-")
    line(p, 54, 88, 12, "se the same network connection.")
    p.output(DATA / "06_utilise.pdf")
    plain("07_utilise.txt", "The new driver lets both workstations utili-",
          "se the same network connection.")

    p = page()
    line(p, 54, 72, 12, "The scanner sends a link to your registered e-")
    line(p, 54, 88, 12, "mail address when the transfer is complete.")
    p.output(DATA / "08_email.pdf")
    plain("09_email.txt", "The scanner sends a link to your registered e-",
          "mail address when the transfer is complete.")

    p = page()
    line(p, 54, 72, 12, "1.")
    line(p, 76, 72, 12, "Open the support menu and select the log")
    line(p, 76, 88, 12, "file for the most recent print job.")
    line(p, 54, 112, 12, "2.")
    line(p, 76, 112, 12, "Save a copy with the service report.")
    p.output(DATA / "10_hanging.pdf")

    p = page()
    p.rect(48, 54, 340, 86)
    p.line(155, 54, 155, 140)
    p.line(48, 77, 388, 77)
    line(p, 55, 70, 11, "Ticket", "B")
    line(p, 162, 70, 11, "Installation notes", "B")
    line(p, 162, 94, 12, "The installer checks the available disk")
    line(p, 162, 110, 12, "space before downloading the driver")
    line(p, 162, 126, 12, "package from the server.")
    p.output(DATA / "11_cell_wrap.pdf")

    p = page()
    line(p, 74, 72, 12, "Select a destination for the backup copy prior")
    line(p, 54, 88, 12, "to closing the preferences window.")
    p.output(DATA / "12_first_indent.pdf")

    wrapped = ("The setup wizard checks the amount of free space on the local disk prior",
               "to copying any files. If space is low, the wizard displays a warning.")
    plain("13_lf.txt", *wrapped)
    plain("14_crlf.txt", *wrapped, eol="\r\n")
    plain("15_continuation.txt",
          "When the connection to the server is restored, printing will resume as",
          "    soon as the first sheet reaches the sensor. The display will then",
          "    show the number of sheets remaining.")

    doc = word_doc()
    manual(doc.add_paragraph(), "The printer checks the paper",
           "size before it starts the job.")
    save_word(doc, "16_shift_enter.docx")

    p = page()
    line(p, 54, 72, 12, "Use the setup wizard to check the connection.")
    line(p, 54, 103, 9, "Older models may require a separate network")
    line(p, 54, 115, 9, "adapter for a wired connection.")
    p.output(DATA / "17_small_print.pdf")

    p = page()
    x = line(p, 54, 72, 12, "Choose ")
    x = line(p, x, 72, 12, "Details", "B")
    line(p, x, 72, 12, " to display the serial")
    line(p, 54, 88, 12, "number of the device.")
    p.output(DATA / "18_bold_inline.pdf")

    doc = word_doc()
    table = doc.add_table(rows=2, cols=1)
    table.style = "Table Grid"
    table.cell(0, 0).text = "Setup note"
    manual(table.cell(1, 0).paragraphs[0], "Enter the name of the print",
           "server assigned to this office.")
    save_word(doc, "19_cell_wrap.docx")

    doc = word_doc()
    manual(doc.add_paragraph(style="List Bullet"), "Check the status",
           "code on the display.")
    doc.add_paragraph("Record the result.", style="List Bullet")
    save_word(doc, "20_list_wrap.docx")

    p = page()
    line(p, 54, 72, 12, "Connect the cable to an unused USB")
    line(p, 54, 88, 12, "port on the back of the printer.")
    p.output(DATA / "21_uppercase.pdf")

    plain("22_three_lines.txt", "Save as", "soon", "as you", "finish.")


def reject_cases():
    p = page()
    line(p, 54, 72, 12, "•  Device status")
    line(p, 54, 88, 12, "•  Code history")
    p.output(DATA / "23_bullets.pdf")

    p = page()
    line(p, 54, 72, 12, "1. Check the event log")
    line(p, 54, 88, 12, "2. In Settings, enable alerts")
    p.output(DATA / "24_numbers.pdf")

    p = page()
    line(p, 54, 72, 14, "Reports", "B")
    line(p, 72, 104, 12, "Weekly output")
    line(p, 72, 141, 12, "Device status")
    line(p, 72, 178, 12, "Code history")
    line(p, 72, 215, 12, "Toner usage")
    p.output(DATA / "25_unmarked.pdf")

    p = page()
    line(p, 54, 75, 20, "Access control")
    line(p, 54, 94, 12, "Panel buttons are disabled during setup.")
    p.output(DATA / "26_large_heading.pdf")

    p = page()
    line(p, 54, 72, 12, "Event log", "B")
    line(p, 54, 104, 12, "In the left pane, select a date to view its events.")
    p.output(DATA / "27_bold_heading.pdf")

    p = page()
    line(p, 54, 72, 12, "For a list of failed transfers, open the")
    line(p, 54, 88, 12, "server menu and choose Activity log")
    line(p, 54, 120, 12, "In the report window, select a date to")
    line(p, 54, 136, 12, "see the transfers for that day")
    p.output(DATA / "28_paragraph_gap.pdf")

    p = page()
    line(p, 74, 72, 12, "For a list of failed transfers, open the")
    line(p, 54, 88, 12, "server menu and choose Activity log")
    line(p, 74, 104, 12, "In the report window, select a date to")
    line(p, 54, 120, 12, "see the transfers for that day")
    p.output(DATA / "29_paragraph_indent.pdf")

    p = page()
    p.rect(48, 55, 156, 60)
    p.line(48, 75, 204, 75)
    p.line(48, 95, 204, 95)
    line(p, 55, 69, 11, "Report name", "B")
    line(p, 55, 89, 11, "Device status")
    line(p, 55, 109, 11, "Code history")
    p.output(DATA / "30_ruled_rows.pdf")

    p = page()
    p.set_fill_color(214, 224, 234)
    p.rect(48, 55, 156, 20, "F")
    p.set_fill_color(239, 243, 247)
    p.rect(48, 95, 156, 20, "F")
    line(p, 55, 69, 11, "Report name", "B")
    line(p, 55, 89, 11, "Device status")
    line(p, 55, 109, 11, "Code history")
    p.output(DATA / "31_unruled_rows.pdf")

    p = page()
    p.rect(48, 55, 312, 63)
    p.line(204, 55, 204, 118)
    p.line(48, 76, 360, 76)
    line(p, 55, 70, 11, "Selected report", "B")
    line(p, 211, 70, 11, "Related report", "B")
    line(p, 55, 92, 11, "Device status")
    line(p, 211, 108, 11, "Code history")
    p.output(DATA / "32_adjacent_cells.pdf")

    p = page()
    p.line(226, 55, 226, 166)
    line(p, 40, 70, 12, "Diagnostics", "B")
    line(p, 250, 70, 12, "Notifications", "B")
    line(p, 40, 90, 11, "For details about a failed job,")
    line(p, 250, 90, 11, "Alerts are off by default.")
    line(p, 40, 105, 11, "choose Tools > Event log")
    line(p, 250, 120, 11, "In Settings, select Alerts to")
    line(p, 250, 135, 11, "receive a message when")
    line(p, 250, 150, 11, "printing stops.")
    p.output(DATA / "33_columns.pdf")

    p = page()
    line(p, 54, 460, 12, "To review the last ten connections,")
    line(p, 54, 476, 12, "choose Tools > Network access")
    p.line(54, 523, 414, 523)
    line(p, 54, 541, 9, "Point of sale terminals     /     Installation guide     /     12")
    p.output(DATA / "34_footer.pdf")

    p = page()
    line(p, 54, 476, 12, "To view recent errors, select")
    line(p, 54, 492, 12, "Reports > Device status")
    p.add_page()
    line(p, 54, 36, 9, "Code reference     /     Service manual     /     23")
    p.line(54, 48, 414, 48)
    line(p, 54, 84, 12, "Each entry includes a timestamp and a description.")
    p.output(DATA / "35_next_header.pdf")

    plain("36_bullets.txt", "Available reports:", "- Device status", "- Code history")
    plain("37_heading.txt", "ACCESS CONTROL", "Panel buttons are disabled during setup.")
    plain("38_blank_line.txt", "For recent events, open the activity log", "",
          "In the report window, select a date to filter the results")
    plain("39_fields.txt", "Connection type: Wireless", "Network name: Studio-5G")

    p = page()
    line(p, 54, 72, 12, "Select the file to display a print pre-")
    line(p, 54, 88, 12, "view before sending it to the printer.")
    p.output(DATA / "40_preview.pdf")
    plain("41_reuse.txt", "Keep the original carton so you can re-",
          "use it when shipping the unit.")

    doc = word_doc()
    doc.add_paragraph("For recent events, open the activity log")
    doc.add_paragraph("In the report window, select a date to filter the results")
    save_word(doc, "42_paragraphs.docx")

    doc = word_doc()
    doc.add_paragraph("Device status", style="List Bullet")
    doc.add_paragraph("Code history", style="List Bullet")
    save_word(doc, "43_items.docx")

    doc = word_doc()
    table = doc.add_table(rows=2, cols=1)
    table.style = "Table Grid"
    table.cell(0, 0).text = "Device status"
    table.cell(1, 0).text = "Code history"
    save_word(doc, "44_cells.docx")

    p = page()
    line(p, 54, 72, 12, "The restore point was created two minutes prior.")
    line(p, 54, 88, 12, "To check its contents, open the archive.")
    p.output(DATA / "45_sentences.pdf")
    plain("46_numbers.txt", "1. Check the event log", "2. In Settings, enable alerts")
    plain("47_preview.txt", "Select the file to display a print pre-",
          "view before sending it to the printer.")
    p = page()
    line(p, 54, 72, 12, "Keep the original carton so you can re-")
    line(p, 54, 88, 12, "use it when shipping the unit.")
    p.output(DATA / "48_reuse.pdf")


def count_cases():
    p = page()
    line(p, 54, 72, 12, "To locate a printer on the network,")
    line(p, 54, 88, 12, "enter its serial number in the search")
    line(p, 54, 104, 12, "box and press Enter.")
    p.output(DATA / "49_middle.pdf")

    p = page()
    line(p, 54, 72, 12, "Check the paper size on the control")
    line(p, 54, 88, 12, "panel, then verify the same paper")
    line(p, 54, 104, 12, "size in the driver settings.")
    p.output(DATA / "50_mixed.pdf")

    p = page()
    line(p, 54, 72, 12, "For details about a failed job,")
    line(p, 54, 88, 12, "open the event log.")
    line(p, 54, 120, 12, "The event log includes the time")
    line(p, 54, 136, 12, "and cause of each failure.")
    p.output(DATA / "51_boundary.pdf")

    plain("52_mixed.txt", "If the print server is offline, select another print",
          "server from the list of available devices.")
    doc = word_doc()
    manual(doc.add_paragraph(), "Compare the serial number on the box with the serial",
           "number on the back of the unit.")
    save_word(doc, "53_mixed.docx")

    plain("54_hyphens.txt", "Enter your e-mail address to receive an e-",
          "mail confirmation.")
    p = page()
    line(p, 54, 72, 12, "The printer ships with one standard paper")
    line(p, 54, 88, 12, "tray. To add a second paper tray, select")
    line(p, 54, 104, 12, "Accessories and choose the correct paper")
    line(p, 54, 120, 12, "tray model.")
    p.output(DATA / "55_three_hits.pdf")


def undecidable_cases():
    plain("56_labels.txt", "Device Status", "Code History")
    p = page()
    line(p, 54, 72, 12, "Default Paper")
    line(p, 54, 88, 12, "Tray Size")
    p.output(DATA / "57_labels.pdf")
    plain("58_spelling.txt", "Select a template to re-", "create the document.")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    find_cases()
    reject_cases()
    count_cases()
    undecidable_cases()
