"""Certificates, diplomas and references of a made-up person, in four languages, and what each one
is. They're worded the way such papers are."""

from dataclasses import dataclass

from landswell.attachments.kinds import AttachmentKind
from landswell.cv.wording import PaperLanguage


@dataclass(frozen=True)
class Paper:
    name: str
    text: str
    kind: AttachmentKind
    title: str | None
    issuer: str | None
    issued_on: str | None
    language: PaperLanguage | None = "en"


PAPERS = (
    Paper(
        "work-en.pdf",
        """\
Saunavuoro Oy
Hatanpään valtatie 1
33100 Tampere

CERTIFICATE OF EMPLOYMENT

This is to certify that Mira Lind has been employed by Saunavuoro Oy as a Software Developer
from 1 August 2024 to 31 May 2026. The employment was permanent and full-time.

Main duties: design and development of the booking service in Python and FastAPI, tests and
deployments with Docker and Kubernetes, and support for the customer team.

Mira's work was excellent. She takes responsibility for what she builds and explains it well.

Tampere, 2 June 2026

Petri Lahtela
CTO""",
        "work_certificate", "Software Developer", "Saunavuoro Oy", "2026-06-02",
    ),
    Paper(
        "tyotodistus.pdf",
        """\
Saunavuoro Oy

TYÖTODISTUS

Mira Lind on työskennellyt Saunavuorolla ohjelmistokehittäjänä 1.8.2024–31.5.2026. Työsuhde oli
vakituinen ja kokoaikainen.

Työtehtävät: varauspalvelun suunnittelu ja kehitys Pythonilla, testaus ja tuotantoon vienti.

Työtaito: erinomainen
Käytös: erinomainen

Tampereella 2.6.2026

Petri Lahtela, teknologiajohtaja""",
        "work_certificate", "Software Developer", "Saunavuoro Oy", "2026-06-02", "fi",
    ),
    Paper(
        "scan_0012.pdf",
        """\
Kaisla Verkkopalvelut Oy
Työtodistus
Otso Kankare
Tehtävänimike: Järjestelmäasiantuntija
Työsuhteen kesto: 15.1.2021 - 30.6.2023
Työsuhde päättyi työntekijän omaan pyyntöön.
Oulu 30.6.2023""",
        "work_certificate", "Järjestelmäasiantuntija", "Kaisla Verkkopalvelut Oy", "2023-06-30",
        "fi",
    ),
    Paper(
        "Zeugnis.pdf",
        """\
Rhabarber Software GmbH

ZEUGNIS

Frau Mira Lind, geboren am 3. Mai 1997, war vom 1. März 2021 bis zum 31. Juli 2022 als
Werkstudentin in unserem Unternehmen beschäftigt.

Zu ihren Aufgaben gehörten die Entwicklung von Schnittstellen in Java und die Pflege der Tests.
Sie erledigte ihre Aufgaben stets zu unserer vollsten Zufriedenheit. Ihr Verhalten gegenüber
Vorgesetzten und Kollegen war jederzeit einwandfrei.

Wir danken ihr für die gute Zusammenarbeit und wünschen ihr für die Zukunft alles Gute.

Berlin, 31.07.2022""",
        "work_certificate", "Werkstudentin", "Rhabarber Software GmbH", "2022-07-31", "de",
    ),
    Paper(
        "intyg.pdf",
        """\
Björkfors Data AB

Arbetsintyg

Härmed intygas att Mira Lind har varit anställd hos Björkfors Data AB som systemutvecklare från
och med 1.6.2020 till och med 31.8.2020. Hennes arbetsuppgifter var att bygga och testa interna
webbtjänster. Hon har arbetat självständigt och är omtyckt av sina kollegor.

Göteborg den 31 augusti 2020""",
        "work_certificate", "Systemutvecklare", "Björkfors Data AB", "2020-08-31", "sv",
    ),
    Paper(
        "experience letter final (2).pdf",
        """\
Dhanshiri Technologies Ltd.
House 12, Road 7, Dhaka

TO WHOM IT MAY CONCERN

This is to certify that Mira Lind worked with us as an Associate Software Engineer from
01.02.2019 to 30.06.2021. During her tenure we found her sincere and hardworking.

We wish her every success in life.

Date: 05.07.2021""",
        "work_certificate", "Associate Software Engineer", "Dhanshiri Technologies Ltd.",
        "2021-07-05",
    ),
    Paper(
        "tutkintotodistus.pdf",
        """\
Tampereen yliopisto

TUTKINTOTODISTUS

Mira Lind
on suorittanut filosofian maisterin tutkinnon 20.6.2024.

Tutkinnon laajuus on 120 opintopistettä ja painotettu keskiarvo 4,21.

Tampereella 24.6.2024
Dekaani""",
        "diploma", "MSc Computer Science", "Tampere University", "2024-06-24", "fi",
    ),
    Paper(
        "degree.pdf",
        """\
Tampere University

DEGREE CERTIFICATE

Mira Lind
has been awarded the degree of
Master of Science
in Computer Science with distinction

Tampere, 24 June 2024
The Dean""",
        "diploma", "MSc Computer Science", "Tampere University", "2024-06-24", "en",
    ),
    Paper(
        "Bachelor certificate.pdf",
        """\
Jamuna Valley University of Engineering
Dhaka, Bangladesh

Know all men by these presents that
Otso Kankare
having completed the requirements of the programme with a CGPA of 3.71 in the scale of 4.00 is
hereby conferred the degree of
Bachelor of Science in Computer Science and Engineering
Given under the seal of the University on 12 March 2018.
Vice Chancellor""",
        "diploma", "Bachelor of Science in Computer Science and Engineering",
        "Jamuna Valley University of Engineering", "2018-03-12",
    ),
    Paper(
        "Urkunde.pdf",
        """\
Hochschule Uferstadt

BACHELORURKUNDE

Die Hochschule Uferstadt verleiht Otso Kankare den akademischen Grad
Bachelor of Science
nach bestandener Prüfung im Studiengang Informatik.

Uferstadt, den 30. September 2019""",
        "diploma", "Bachelor of Science", "Hochschule Uferstadt", "2019-09-30", "de",
    ),
    Paper(
        "transcript.pdf",
        """\
Tampere University
TRANSCRIPT OF RECORDS
Lind, Mira
Master's Programme in Computer Science
Course Credits ECTS Grade Date
COMP.SE.110 Software Design 5 5 12.12.2022
COMP.SEC.300 Secure Programming 5 4 20.5.2023
Master of Science thesis 30 4 1.6.2024
Total 120 ECTS
Printed 25.6.2024""",
        "transcript", "MSc Computer Science", "Tampere University", "2024-06-25", "en",
    ),
    Paper(
        "suoritusote.pdf",
        """\
Tampereen yliopisto
Opintosuoritusote
Mira Lind
Opintojakso Laajuus Arvosana Suorituspäivä
Ohjelmistojen suunnittelu 5 op 5 12.12.2022
Tietokannat 5 op 4 20.5.2023
Yhteensä 120 op
25.6.2024""",
        "transcript", "MSc Computer Science", "Tampere University", "2024-06-25", "fi",
    ),
    Paper(
        "Coursera 8ZQ7KX.pdf",
        """\
Nov 14, 2025
Mira Lind
has successfully completed
Building Reliable Data Pipelines
an online non-credit course authorized by Kelohonka Academy and offered through Coursera
COURSE CERTIFICATE
Verify at [link]""",
        "certificate", "Building Reliable Data Pipelines", "Kelohonka Academy", "2025-11-14", "en",
    ),
    Paper(
        "AWS Certified Developer Associate certificate.pdf",
        """\
Mira Lind
has successfully completed the AWS Certification requirements and has achieved their:
AWS Certified Developer - Associate
Issue Date Mar 03, 2025
Expiration Date Mar 03, 2028
Validation Number 8c1f7f0b1c3f4d
Amazon Web Services Training and Certification""",
        "certificate", "AWS Certified Developer - Associate", "Amazon Web Services", "2025-03-03",
        "en",
    ),
    Paper(
        "todistus.pdf",
        """\
TODISTUS

Mira Lind on suorittanut kurssin Tietoturvan perusteet (2 op).
Kurssi sisälsi luentoja ja harjoituksia.

Tampere 14.5.2023
Kelohonka-opisto""",
        "certificate", "Tietoturvan perusteet (2 op)", "Kelohonka-opisto", "2023-05-14", "fi",
    ),
    Paper(
        "Kursintyg.pdf",
        """\
KURSINTYG
Mira Lind har genomgått kursen
Agil projektledning
Göteborg 2024-11-05
Björkfors Data AB""",
        "certificate", "Agil projektledning", "Björkfors Data AB", "2024-11-05", "sv",
    ),
    Paper(
        "TRF.pdf",
        """\
IELTS Test Report Form
ACADEMIC
Family Name LIND First Name MIRA
Test Results
Listening 8.5 Reading 8.0 Writing 7.0 Speaking 7.5
Overall Band Score 8.0
CEFR Level C1
Date 14/09/2021""",
        "language", "IELTS", None, "2021-09-14", "en",
    ),
    Paper(
        "yki todistus.pdf",
        """\
YLEINEN KIELITUTKINTO
Todistus suomen kielen keskitason tutkinnosta
Mira Lind
Tutkintopäivä 12.4.2025
Tekstin ymmärtäminen 4
Puheen ymmärtäminen 3
Kirjoittaminen 3
Puhuminen 4
Kielitaidon yleisarvio: 3""",
        "language", "YKI, Finnish", None, "2025-04-12", "fi",
    ),
    Paper(
        "Suosituskirje.pdf",
        """\
Suosituskirje

Olen toiminut Mira Lindin esihenkilönä Saunavuorolla kaksi vuotta. Mira oppii nopeasti ja auttaa
muita. Suosittelen häntä lämpimästi ohjelmistokehittäjän tehtäviin.

Ystävällisin terveisin

Petri Lahtela
Teknologiajohtaja, Saunavuoro Oy
2.6.2026""",
        "reference", "Software Developer", "Saunavuoro Oy", "2026-06-02", "fi",
    ),
    Paper(
        "recommendation Otso.pdf",
        """\
To whom it may concern

I was Otso's teacher at Kelohonka Academy for two years, and it is a pleasure to recommend Otso for
any position in software development. Otso asks good questions and finishes what he starts. Please
don't hesitate to contact me.

Kind regards,

Helena Ruusuvirta
Senior Lecturer
12 May 2023""",
        "reference", None, "Helena Ruusuvirta", "2023-05-12",
    ),
    Paper(
        "Thesis.pdf",
        """\
Mira Lind
Finding errors in sensor data with Python
Master of Science Thesis
Faculty of Information Technology
Examiners: Professor Aino Kettula
June 2024
ABSTRACT
Sensors in buildings fail in ways that nobody notices. This thesis compares four methods.""",
        "work_sample", "Finding errors in sensor data with Python", None, "2024-06",
    ),
    # Scans: only the name says something.
    Paper(
        "Mira_Lind_tyotodistus_Saunavuoro_2026.pdf", "",
        "work_certificate", "Software Developer", "Saunavuoro Oy", None, None,
    ),
    Paper("IELTS_TRF_2021.pdf", "", "language", "IELTS", None, None, None),
    Paper("IMG_20260612_101112.pdf", "", "other", None, None, None, None),
    Paper(
        "Mira Lind AWS Solutions Architect certificate.pdf", "",
        "certificate", "AWS Solutions Architect", None, None, None,
    ),
)  # fmt: skip
