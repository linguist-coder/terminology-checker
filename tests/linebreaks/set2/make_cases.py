"""Build the independent line-wrap fixtures. Run with Python 3, fpdf2 and python-docx."""
from pathlib import Path
from datetime import datetime, timezone

from docx import Document
from docx.shared import Pt
from fpdf import FPDF


DATA = Path(__file__).resolve().parent / "data"


def page():
    p = FPDF(unit="pt", format="letter")
    p.set_creation_date(datetime(2025, 1, 1, tzinfo=timezone.utc))
    p.set_auto_page_break(False)
    p.set_draw_color(105, 115, 125)
    p.set_line_width(0.65)
    p.add_page()
    return p


def line(p, x, y, size, text, style="", *, right=576):
    """All PDF coordinates are points, y is the baseline measured from the top."""
    p.set_font("Helvetica", style, size)
    end = x + p.get_string_width(text)
    if end > right + 0.1:
        raise ValueError((text, end, right))
    p.text(x, y, text)
    return end


def block(p, x, baselines, size, lines, style="", *, right=576):
    assert len(baselines) == len(lines)
    for y, text in zip(baselines, lines):
        line(p, x, y, size, text, style, right=right)


def centered(p, cx, y, size, text, style=""):
    p.set_font("Helvetica", style, size)
    line(p, cx - p.get_string_width(text) / 2, y, size, text, style)


def justified(p, x, y, size, text, width):
    p.set_font("Helvetica", "", size)
    words = text.split()
    gap = (width - sum(p.get_string_width(w) for w in words)) / (len(words) - 1)
    if gap < 0:
        raise ValueError(text)
    for word in words:
        x = line(p, x, y, size, word) + gap


def bullet(p, x, y):
    p.ellipse(x, y - 6, 4, 4, style="F")


def ports(p):
    # Rear connector plate with two sockets and a cable guide.
    p.rect(72, 74, 230, 76)
    for x in (103, 171):
        p.rect(x, 99, 42, 21)
        p.rect(x + 5, 104, 32, 5)
    p.ellipse(246, 98, 24, 24)


def save(p, name):
    p.output(str(DATA / (name + ".pdf")))


def txt(name, *lines, eol="\n"):
    (DATA / (name + ".txt")).write_bytes((eol.join(lines) + eol).encode("utf-8"))


def word():
    d = Document()
    d.styles["Normal"].font.name = "Arial"
    d.styles["Normal"].font.size = Pt(11)
    d.styles["Normal"].paragraph_format.space_after = Pt(10)
    return d


def save_word(d, name):
    d.save(str(DATA / (name + ".docx")))


def find_cases():
    p = page()
    block(p, 72, [91, 107, 123], 12, [
        "Remove all staples before scanning.",
        "Load the stack face up in the automatic",
        "document feeder and adjust the side guides."])
    save(p, "f01_ragged")

    p = page()
    justified(p, 72, 91, 12, "For two-sided originals, select the automatic document", 352)
    justified(p, 72, 107, 12, "feeder as the input source and check the page size", 352)
    line(p, 72, 123, 12, "before starting the scan.")
    save(p, "f02_justified")

    p = page()
    p.rect(72, 72, 102, 112)
    p.line(72, 98, 174, 98)
    line(p, 82, 89, 11, "Input source", "B")
    block(p, 82, [115, 129, 143, 157, 171], 12, [
        "Use the", "automatic", "document", "feeder for", "loose sheets."], right=166)
    save(p, "f03_three_lines")

    p = page()
    block(p, 72, [90, 106], 12, [
        "For large print jobs, the driver can utili-",
        "se the full capacity of the local cache."])
    save(p, "f04_utilise")
    txt("f05_utilise", "During an unattended installation, the setup program can utili-",
        "se the settings stored in the response file.")

    p = page()
    block(p, 72, [90, 106], 12, [
        "For each recipient, enter a valid e-",
        "mail address in the directory."])
    save(p, "f06_email")
    txt("f07_email", "When a job fails, the print server sends an e-",
        "mail notification to the queue owner.")

    p = page()
    for y in (90, 128):
        bullet(p, 72, y)
    block(p, 90, [90, 106, 128], 12, [
        "Save a copy of the current configuration prior",
        "to installing the new driver.",
        "Restart the print service after installation."])
    save(p, "f08_hanging")

    p = page()
    p.rect(72, 72, 350, 88)
    p.line(72, 98, 422, 98)
    p.line(180, 72, 180, 160)
    line(p, 82, 89, 11, "Operation", "B")
    line(p, 190, 89, 11, "Effect", "B")
    line(p, 82, 116, 11, "Reset")
    block(p, 190, [116, 131, 146], 11, [
        "The controller restarts and restores factory",
        "settings for all network interfaces",
        "except the management port."], right=413)
    save(p, "f09_single_cell")

    p = page()
    line(p, 98, 90, 12, "To launch the utility, open the Start")
    block(p, 72, [106, 122], 12, [
        "Menu and select the folder named",
        "Office Tools."])
    save(p, "f10_first_indent")

    txt("f11_lf", "Once the installation is complete, open the settings for the default",
        "    printer and check that the paper size matches the stock loaded in",
        "    the main tray.")
    txt("f12_crlf", "After changing the network address, make a note of the current default",
        "    gateway and confirm that the workstation can still reach the shared",
        "    folder on the server.", eol="\r\n")

    d = word()
    a = d.add_paragraph("Disconnect the external power")
    a.add_run().add_break()
    a.add_run("supply before moving the scanner.")
    save_word(d, "f13_manual")

    p = page()
    line(p, 72, 51, 12, "The rear panel has two data connectors and a power socket.")
    ports(p)
    block(p, 72, [166, 178], 9, [
        "Figure 2. Connect the cable to the USB",
        "Port on the left side of the rear panel."])
    save(p, "f14_caption")

    p = page()
    x = line(p, 72, 90, 12, "Select ")
    x = line(p, x, 90, 12, "Details", "B")
    line(p, x, 90, 12, " to display the serial")
    line(p, 72, 106, 12, "number of the attached device.")
    save(p, "f15_mid_bold")

    p = page()
    for x, title, body in [
        (54, "Local jobs", ["On the workstation, open the print", "queue and pause all active jobs.",
                             "Leave the window open."]),
        (324, "Shared jobs", ["On the server, check the print", "queue for jobs from other users.",
                              "Wait for those jobs to finish."])]:
        line(p, x, 78, 14, title, "B")
        block(p, x, [104, 120, 136], 12, body, right=x + 230)
    save(p, "f16_parallel")

    p = page()
    p.rect(45, 65, 522, 91)
    for x in (219, 393):
        p.line(x, 65, x, 156)
    p.line(45, 91, 567, 91)
    for x, title, body in [
        (54, "Connection", ["Select the nearest access", "point from the list of", "available networks."]),
        (228, "Registration", ["Enter the device serial", "number as shown on", "the rear label."]),
        (402, "Shutdown", ["Disconnect the power", "cable after the status", "light goes out."])]:
        line(p, x, 82, 11, title, "B")
        block(p, x, [110, 125, 140], 11, body, right=x + 156)
    save(p, "f17_three_cells")

    p = page()
    block(p, 72, [90, 106], 12, [
        "The new driver supports Windows",
        "11 on both desktop and laptop PCs."])
    save(p, "f18_digit")

    p = page()
    block(p, 72, [90, 118, 146, 174], 12, [
        "When setting up a static address,",
        "copy the value of the default",
        "gateway from the network profile",
        "into the corresponding field."])
    save(p, "f19_double")

    p = page()
    block(p, 72, [90, 111, 132, 153], 12, [
        "To check the toner level, press",
        "the supply icon on the control",
        "panel and wait for the gauge",
        "to appear."])
    save(p, "f20_one_half")

    p = page()
    for y, label in [(90, "Close the viewer."), (106, "Run the export again.")]:
        bullet(p, 72, y)
        line(p, 90, y, 12, label)
    block(p, 72, [128, 144], 12, [
        "If the export fails again, attach the log",
        "file to your support request."])
    save(p, "f21_after_list")

    p = page()
    x = line(p, 72, 90, 12, "Remote access. ", "B")
    line(p, x, 90, 12, "Only members of the support")
    line(p, 72, 106, 12, "team can open a remote session.")
    save(p, "f22_run_in")

    p = page()
    centered(p, 306, 108, 14, "Read the Quick Start")
    centered(p, 306, 126, 14, "Guide before installation.")
    save(p, "f23_centered")

    p = page()
    p.set_fill_color(239, 245, 248)
    p.rect(72, 72, 267, 83, style="DF")
    line(p, 85, 91, 11, "Note", "B")
    block(p, 85, [114, 130], 12, [
        "The update wizard creates a backup",
        "copy of your profile before migration."], right=327)
    save(p, "f24_box")

    p = page()
    x = line(p, 72, 90, 12, "For driver information, open ")
    line(p, x, 90, 12, "Device", "U")
    x = line(p, 72, 106, 12, "Manager", "U")
    line(p, x, 106, 12, " and expand the device list.")
    save(p, "f25_underlined")

    txt("f26_markdown", "## Export settings", "",
        "- Select a destination folder and choose a file",
        "  format from the drop-down list.", "- Click **Export** to save the report.")

    d = word()
    t = d.add_table(rows=2, cols=2)
    t.style = "Table Grid"
    t.cell(0, 0).text = "Mode"
    t.cell(0, 1).text = "Action"
    t.cell(1, 0).text = "Duplex"
    a = t.cell(1, 1).paragraphs[0]
    a.add_run("Turn the page on the long").add_break()
    a.add_run("edge").bold = True
    a.add_run(" when printing in portrait mode.")
    save_word(d, "f27_word_cell")

def reject_cases():
    p = page()
    for y, label in [(90, "Audio output"), (106, "Tray selection"), (122, "Paper size")]:
        bullet(p, 72, y)
        line(p, 90, y, 12, label)
    save(p, "r28_bullets")

    p = page()
    for y, num, label in [(90, "1.", "Test print"), (106, "2.", "Quality settings"),
                          (122, "3.", "Colour calibration")]:
        line(p, 72, y, 12, num)
        line(p, 92, y, 12, label)
    save(p, "r29_numbered")

    p = page()
    line(p, 72, 80, 14, "Configuration categories", "B")
    block(p, 88, [112, 151, 190, 229], 12, [
        "Local network", "Printer preferences", "User accounts", "System updates"])
    save(p, "r30_spaced_items")

    p = page()
    line(p, 72, 90, 22, "Access Control")
    block(p, 72, [111, 127], 12, [
        "Panel buttons remain locked until a user",
        "enters a valid code."])
    save(p, "r31_large_heading")

    p = page()
    line(p, 72, 90, 12, "Daily Backup", "B")
    block(p, 72, [120, 136], 12, [
        "Copy the archive to a separate drive",
        "at the end of each day."])
    save(p, "r32_bold_heading")

    p = page()
    block(p, 72, [90, 106, 144, 160], 12, [
        "The routing service is disabled",
        "by default",
        "Gateway addresses are assigned",
        "by the network administrator"])
    save(p, "r33_para_gap")

    p = page()
    line(p, 94, 90, 12, "A steady green light on the front")
    line(p, 72, 106, 12, "of the unit indicates normal operation")
    line(p, 94, 122, 12, "Mode changes take effect as soon")
    line(p, 72, 138, 12, "as the light stops flashing")
    save(p, "r34_para_indent")

    p = page()
    p.rect(72, 68, 305, 96)
    p.line(211, 68, 211, 164)
    for y in (92, 116, 140):
        p.line(72, y, 377, y)
    line(p, 82, 84, 11, "Parameter", "B")
    line(p, 221, 84, 11, "Default", "B")
    block(p, 82, [108, 132, 156], 11, ["network", "printer", "timeout"])
    block(p, 221, [108, 132, 156], 11, ["office", "reception", "30 seconds"])
    save(p, "r35_ruled")

    p = page()
    for x, heading, rows in [
        (72, "Field", ["Job status", "Report format", "Output folder"]),
        (256, "Current value", ["Complete", "PDF", "Shared reports"])]:
        line(p, x, 86, 11, heading, "B")
        block(p, x, [108, 124, 140], 11, rows)
    save(p, "r36_unruled")

    p = page()
    p.rect(72, 68, 338, 72)
    p.line(229, 68, 229, 140)
    p.line(72, 92, 410, 92)
    line(p, 82, 84, 11, "Action", "B")
    line(p, 239, 84, 11, "Category", "B")
    line(p, 82, 109, 12, "Test print")
    line(p, 239, 125, 12, "Quality assurance")
    save(p, "r37_side_cells")

    p = page()
    line(p, 54, 78, 14, "Extra copies", "B")
    line(p, 324, 78, 14, "Stalled jobs", "B")
    block(p, 54, [104, 120, 136], 12, [
        "For additional copies, select Print",
        "and enter the number of copies",
        "in the dialog box."], right=284)
    block(p, 324, [104, 120, 136], 12, [
        "To clear a stalled job, open the",
        "queue and select the document",
        "that you want to cancel."])
    save(p, "r38_cross_column")

    p = page()
    block(p, 72, [674, 690], 12, [
        "Step 4. Check the orientation in the",
        "preview window and click Print"])
    p.line(72, 724, 540, 724)
    line(p, 72, 742, 9, "Quality Assurance Handbook", "I")
    line(p, 525, 742, 9, "14")
    save(p, "r39_footer")

    p = page()
    block(p, 72, [686, 702], 12, [
        "Step 3. Open the settings window",
        "and select Network"])
    p.add_page()
    line(p, 72, 48, 10, "Printer Maintenance", "B")
    p.line(72, 59, 540, 59)
    line(p, 72, 98, 12, "Step 4. Verify the address shown in the dialog.")
    save(p, "r40_header")

    txt("r41_list", "Available options", "- Secure print", "- Queue management",
        "- Automatic updates")
    txt("r42_heading", "## Remote Access", "Point the browser at the address shown on the display.")
    txt("r43_blank", "The device accepts connections only from the local network", "",
        "Printer settings can be changed by the owner of each queue")
    txt("r44_keys", "Connection: Network", "Printer: Lobby", "Mode: Duplex")
    txt("r45_preview", "Use the arrow keys to pre-", "view each page before printing.")

    p = page()
    block(p, 72, [90, 106], 12, [
        "After a cancelled job, you can re-",
        "use the same sheets for a test run."])
    save(p, "r46_reuse")
    txt("r47_compound", "The setup program installs the network-",
        "printer driver on every workstation.")

    d = word()
    d.add_paragraph("Selected connection type: Network")
    d.add_paragraph("Printer names are assigned by the administrator.")
    save_word(d, "r48_word_paras")

    d = word()
    for label in ("Audio output", "Tray selection", "Colour mode"):
        d.add_paragraph(label, style="List Bullet")
    save_word(d, "r49_word_list")

    d = word()
    t = d.add_table(rows=3, cols=1)
    t.style = "Table Grid"
    for i, label in enumerate(("Field name", "Job status", "Report format")):
        t.cell(i, 0).text = label
    save_word(d, "r50_word_cells")

    p = page()
    block(p, 72, [90, 106, 122], 12, [
        "The backup ran one day prior.",
        "To check the time, open the",
        "activity log."])
    save(p, "r51_sentence")

    p = page()
    line(p, 72, 90, 13, "3.2  Network Setup", "B")
    block(p, 72, [110, 126], 12, [
        "Time estimates depend on the number",
        "of workstations in the office."])
    save(p, "r52_section")

    p = page()
    for y, label in [(90, "Device name"), (106, "Local network")]:
        bullet(p, 72, y)
        line(p, 90, y, 12, label)
    block(p, 72, [126, 142], 12, [
        "Printer preferences are stored separately",
        "for each user."])
    save(p, "r53_list_exit")

    p = page()
    ports(p)
    line(p, 72, 165, 10, "Figure 3. Rear panel", "I")
    block(p, 72, [191, 207], 12, [
        "Buttons on the front of the unit control",
        "the display brightness."])
    save(p, "r54_caption_exit")


def count_cases():
    p = page()
    block(p, 72, [90, 106, 122], 12, [
        "When a document stops printing,",
        "open the print queue and check",
        "the status of the first job."])
    save(p, "c55_unsplit")

    p = page()
    block(p, 72, [90, 106, 122, 138], 12, [
        "Open the Start Menu and select",
        "Settings. To return to the Start",
        "Menu from another application,",
        "press the Windows key."])
    save(p, "c56_mixed")

    p = page()
    block(p, 72, [90, 106, 134, 150], 12, [
        "Record the address displayed",
        "beside Default Gateway.",
        "The default gateway must be",
        "reachable from this workstation."])
    save(p, "c57_two_paras")

    txt("c58_repeated", "The log file for the current job and the log file for the previous",
        "job are kept in separate folders.", eol="\r\n")


def ambiguous_cases():
    p = page()
    block(p, 72, [90, 106], 12, ["Network", "Printer"])
    save(p, "u59_labels")
    txt("u60_recover", "On Friday the service team will re-", "cover the device.")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    find_cases()
    reject_cases()
    count_cases()
    ambiguous_cases()
