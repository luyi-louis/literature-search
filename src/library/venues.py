"""One name for each journal and each conference, whatever the way it is written: « JLT », « J. Light. Tech. », « Journal of Lightwave Technology ».

    find('J. Light. Tech.') -> Venue(name='Journal of Lightwave Technology', short='J. Lightwave Technol.', kind='journal') or None

Abbreviations: those the journals ask for; a conference has none: its name in full, without its number, its year or its place.
What is not in the table is left as it is written, never guessed.
"""
import difflib
import re
import unicodedata
from typing import NamedTuple


class Venue(NamedTuple):
    name: str
    short: str
    kind: str                               # 'journal' | 'conference' | 'preprint'


# name | abbreviation | other writings, separated by « ; »  (case, dots, spaces, « IEEE », « The » and « Proceedings of » do not count)
JOURNALS = """
Journal of Lightwave Technology | J. Lightwave Technol. | JLT; J. Light. Tech.; J. Light. Technol.; J. Lightw. Technol.; J. Lightwave Tech.
IEEE Photonics Technology Letters | IEEE Photon. Technol. Lett. | PTL; Phot. Tech. Lett.; Photonics Technol. Lett.
IEEE Photonics Journal | IEEE Photon. J. | PJ; Phot. J.; JPHOT
IEEE Journal of Quantum Electronics | IEEE J. Quantum Electron. | JQE; J. Quant. Elec.; J. Quant. Electron.
IEEE Journal of Selected Topics in Quantum Electronics | IEEE J. Sel. Top. Quantum Electron. | JSTQE; JTSQE; J. Selected Topics in Quant. Elec.; J. Sel. Topics Quantum Electron.
IEEE Journal on Selected Areas in Communications | IEEE J. Sel. Areas Commun. | JSAC; J-SAC; J. Select. Area Com.; Journal of Selected Areas in Communications; J. Selected Areas in Communications
IEEE Transactions on Information Theory | IEEE Trans. Inf. Theory | TIT; TIF; Trans. Inform. Theory; IRE Trans. Inf. Theory
IEEE Transactions on Communications | IEEE Trans. Commun. | TCOM; TransCom; Trans. Com.
IEEE Transactions on Signal Processing | IEEE Trans. Signal Process. | TSP; Trans Sig Proc
IEEE Transactions on Acoustics, Speech, and Signal Processing | IEEE Trans. Acoust. Speech Signal Process. | TASSP
IEEE Transactions on Cognitive Communications and Networking | IEEE Trans. Cogn. Commun. Netw. | TCCN
IEEE Transactions on Broadcasting | IEEE Trans. Broadcast. | TransBroad
IEEE Transactions on Information Forensics and Security | IEEE Trans. Inf. Forensics Secur. | TIFS
IEEE Communications Letters | IEEE Commun. Lett. | CommL
IEEE Communications Magazine | IEEE Commun. Mag. | ComMag
IEEE Communications Surveys & Tutorials | IEEE Commun. Surv. Tutor. | Com.Surv.Ttuto.; Communications Surveys and Tutorials
IEEE Wireless Communications Letters | IEEE Wirel. Commun. Lett. | WCL
IEEE Signal Processing Letters | IEEE Signal Process. Lett. | SPL
IEEE Signal Processing Magazine | IEEE Signal Process. Mag. | SPM
IEEE Access | IEEE Access | Access
IEEE Journal of Solid-State Circuits | IEEE J. Solid-State Circuits | JSSC
Proceedings of the IEEE | Proc. IEEE | proc.ieee
Journal of Optical Communications and Networking | J. Opt. Commun. Netw. | JOCN
Optics Express | Opt. Express | OE
Optics Letters | Opt. Lett. | OL
Applied Optics | Appl. Opt. | AO
Optica | Optica | OPTICA
Optica Quantum | Optica Quantum |
Optical Materials Express | Opt. Mater. Express | OME
Optical Materials: X | Opt. Mater. X | OMX
Biomedical Optics Express | Biomed. Opt. Express | BOE
Advances in Optics and Photonics | Adv. Opt. Photon. | AOP; Adv. Opt. Photonics
Photonics Research | Photon. Res. | PhotRes
Journal of the Optical Society of America | J. Opt. Soc. Am. | JOSA
Journal of the Optical Society of America A | J. Opt. Soc. Am. A | JOSA A; OSA-A
Journal of the Optical Society of America B | J. Opt. Soc. Am. B | JOSA B; OSA-B
Optics Communications | Opt. Commun. | OC
Optical Fiber Technology | Opt. Fiber Technol. | OFT
Optics & Laser Technology | Opt. Laser Technol. | OLT; Optics and Laser Technology
Optical and Quantum Electronics | Opt. Quantum Electron. | OQE
Optik | Optik | Optik - International Journal for Light and Electron Optics
Laser & Photonics Reviews | Laser Photonics Rev. | LPR; Laser and Photonics Reviews; Laser Photon. Rev.
Laser Physics Letters | Laser Phys. Lett. | LPL
Light: Science & Applications | Light Sci. Appl. | LSA; Light: Science and Applications
Nanophotonics | Nanophotonics | nanophot.
APL Photonics | APL Photonics |
ACS Photonics | ACS Photonics |
Journal of Optics | J. Opt. | J. Optics; JO
Journal of Optical Communications | J. Opt. Commun. | JOC
Journal of Modern Optics | J. Mod. Opt. | JMO
Electronics Letters | Electron. Lett. | EL; Elec. Lett.
Bell System Technical Journal | Bell Syst. Tech. J. | BSTJ
AT&T Technical Journal | AT&T Tech. J. | ATT
Applied Physics Letters | Appl. Phys. Lett. | APL
Journal of Applied Physics | J. Appl. Phys. | JAP
AIP Advances | AIP Adv. |
Physical Review | Phys. Rev. | PR
Physical Review A | Phys. Rev. A | PRA; PRL A
Physical Review B | Phys. Rev. B | PRB; PRL B
Physical Review D | Phys. Rev. D | PRD; PRL D
Physical Review E | Phys. Rev. E | PRE
Physical Review X | Phys. Rev. X | PRX
Physical Review Applied | Phys. Rev. Appl. | PRAppl
Physical Review Letters | Phys. Rev. Lett. | PRL
Reviews of Modern Physics | Rev. Mod. Phys. | RMP
Physics Letters A | Phys. Lett. A | PLA
Physica D: Nonlinear Phenomena | Physica D | PhysicaD
American Journal of Physics | Am. J. Phys. | AJP
New Journal of Physics | New J. Phys. | NJP
Journal of the Korean Physical Society | J. Korean Phys. Soc. | JKPS
Chinese Physics B | Chin. Phys. B | CPB
Chinese Physics Letters | Chin. Phys. Lett. | CPL
Annalen der Physik | Ann. Phys. |
Progress in Quantum Electronics | Prog. Quantum Electron. | PQE
Reports on Mathematical Physics | Rep. Math. Phys. |
Review of Scientific Instruments | Rev. Sci. Instrum. | RSI
Nature | Nature | nat
Nature Photonics | Nat. Photonics | nat.phot; Nat. Photon.
Nature Physics | Nat. Phys. |
Nature Communications | Nat. Commun. | nat.com
Scientific Reports | Sci. Rep. | nat.sci.rep; Sci Rep
Science | Science | sci.
Science Advances | Sci. Adv. |
Proceedings of the National Academy of Sciences | Proc. Natl. Acad. Sci. | PNAS
Quantum | Quantum |
Nanoscale | Nanoscale |
Sensors | Sensors |
Applied Sciences | Appl. Sci. | ApplSci
Materials | Materials |
Mathematics | Mathematics |
Annals of Telecommunications | Ann. Telecommun. | Ann Telecom
Wireless Communications and Mobile Computing | Wirel. Commun. Mob. Comput. | WCMC
Physica Status Solidi | Phys. Status Solidi | PSS
IEICE Transactions on Communications | IEICE Trans. Commun. |
"""
CONFERENCES = """
European Conference on Optical Communication | ECOC; European Conference and Exhibition on Optical Communication; European Conference on Optical Communications
Optical Fiber Communication Conference | OFC; OCF; OFC/NFOEC; NFOEC; Conference on Optical Fiber Communication; Optical Fiber Communications Conference; Optical Fiber Communications Conference and Exhibition; Optical Fiber Communication Conference and Exhibition; Optical Fiber Communication Conference and the National Fiber Optic Engineers Conference
OptoElectronics and Communications Conference | OECC; Opto-Electronics and Communications Conference
Asia Communications and Photonics Conference | ACP
Advanced Photonics Congress | APC; Advanced Photonics; SPPCom; Signal Processing in Photonic Communications
Conference on Lasers and Electro-Optics | CLEO
International Conference on Transparent Optical Networks | ICTON
International Conference on Optical Fiber Sensors | OFS; Optical Fiber Sensors
IEEE Photonics Conference | IPC; IPCon
IEEE International Conference on Communications | ICC
IEEE Global Communications Conference | GLOBECOM; Global Telecommunications Conference; Global Telecommunications Conference (GLOBECOM)
IEEE International Conference on Acoustics, Speech, and Signal Processing | ICASSP
IEEE International Symposium on Information Theory | ISIT; Proceedings. International Symposium on Information Theory
International Conference on Computing, Networking and Communications | ICNC
IEEE International Symposium on Broadband Multimedia Systems and Broadcasting | BMSB
IEEE Vehicular Technology Conference | VTC
IEEE International Electron Devices Meeting | IEDM
Frontiers in Optics | FiO
International Conference on Optical Communications and Networks | ICOCN
International Conference on Lightning Protection | ICLP
International Conference on Telecommunications and Signal Processing |
ITG Symposium on Photonic Networks | Photonic Networks; Photonic Networks ITG Symposium
"""
NUMBER = re.compile(r"\b(19|20)\d\d\b|\b\d+(st|nd|rd|th)\b", re.I)


def bare(text):
    """What is compared: small letters and digits, without what does not tell one venue from another."""
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.replace('&', ' and ')) if not unicodedata.combining(c)).lower()
    words = re.findall(r'[a-z0-9]+', re.sub(r'\\', '', text))
    while words and words[0] in ('the', 'ieee', 'ire', 'proceedings', 'proc', 'of', 'in'):
        words.pop(0)
    return ''.join(words)


def _table():
    table = {}

    def add(venue, names):
        for name in names:
            table.setdefault(bare(name) or name.lower(), venue)
    lines = [[part.strip() for part in line.split('|')] for line in JOURNALS.strip().splitlines()]
    for name, short, _ in lines:                    # the names first: no code takes the place of a name
        add(Venue(name, short, 'journal'), (name, short))
    for name, short, others in lines:
        add(Venue(name, short, 'journal'), filter(None, map(str.strip, others.split(';'))))
    for line in CONFERENCES.strip().splitlines():
        name, others = (part.strip() for part in line.split('|'))
        add(Venue(name, name, 'conference'), [name, *filter(None, map(str.strip, others.split(';')))])
    add(Venue('arXiv', 'arXiv', 'preprint'), ['arXiv', 'ArXivs', 'arXiv preprint', 'CoRR'])
    table['procieee'] = table['proceedingsoftheieee'] = Venue('Proceedings of the IEEE', 'Proc. IEEE', 'journal')
    return table


TABLE = _table()
LONG = [name for name, venue in TABLE.items() if venue.kind == 'conference' and len(name) > 25]


def codes(venue):
    """Its other writings, in the order of the table: ['JLT', 'J. Light. Tech.', …]."""
    for line in (JOURNALS + CONFERENCES).strip().splitlines():
        parts = [part.strip() for part in line.split('|')]
        if parts[0] == venue.name:
            return [name.strip() for name in parts[-1].split(';') if name.strip()]
    return []


def find(text):
    """The venue this writing names, or None."""
    if not text:
        return None
    whole = re.sub(r'[^a-z0-9]', '', text.lower())
    if whole in TABLE:
        return TABLE[whole]
    text = re.split(r'\s+(?:and|&)\s+(?=20\d\d\s)', text)[0]                    # two conferences held together: the first
    text = NUMBER.sub(' ', re.sub(r'\([^()]*\)', ' ', text)).strip()
    first = re.split(r'[,.;]\s|[,.]$', text)[0]
    for form in (text, first, first.partition(' ')[2]):         # the last: « OFC Optical Fiber Communications Conference »
        found = TABLE.get(bare(form) or '-')
        if found:
            return found
    near = difflib.get_close_matches(bare(first), LONG, 1, 0.95)            # « Internationnal Conference on … »
    return TABLE[near[0]] if near else None
