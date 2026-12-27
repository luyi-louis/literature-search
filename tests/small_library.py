"""A library of made-up PDFs, for the tests of the server and of the page. HOSTILE: a document that tries to write in the page."""
import shutil

import tinypdf

ARTICLES, BOOKS = 'B___Physics/B___P_Photonics/B___P_P_Articles', 'B___Physics/B___P_Photonics/B___P_P_Books'
PAPER = f'{ARTICLES}/(2018, Aldermoor, ACP) Dispersion of hollow fibres.pdf'
BOOK = f'{BOOKS}/(Bexfield, 2004) A treatise on amplifiers.pdf'
COPY = 'C_Archives/Kept/the same treatise.pdf'
SCAN = 'B___Mathematics/B___M_Courses/( ENSSAT, CARROW ) Lectures on series.pdf'
LOCKED = f'{ARTICLES}/(2011, Dunstane, OE) A locked report.pdf'
HOSTILE = f'{ARTICLES}/(2020, <b>Garrick<b>, OFC) <img src=x onerror="hurt=1"> on injections.pdf'
SMALL = 130                             # little notes, two in each year from 1960


def make(place):
    tinypdf.write(place / PAPER, ['Dispersion of hollow fibres\nWe measure the chromatic dispersion of a hollow fibre.', 'Loop and receiver.',
                                  'The dispersion slope is small.\nThe zoetrope counts the photons.', 'Conclusion.'])
    tinypdf.write(place / BOOK, [f'Page {n}\nThe amplifier adds noise. The gain of stage {n} is flat.' for n in range(1, 151)], title='A treatise on amplifiers')
    (place / COPY).parent.mkdir(parents=True)
    shutil.copyfile(place / BOOK, place / COPY)
    tinypdf.write(place / SCAN, [None, None])
    tinypdf.write(place / LOCKED, ['Nobody reads this.'], password='x')
    tinypdf.write(place / HOSTILE, ['<script>hurt=1</script> injections <img src=x onerror=hurt=1> and more words'])
    for n in range(SMALL):
        tinypdf.write(place / f'B___Signal_Processing/B___S_Articles/({1960 + n // 2}, Everleigh, JLT) Note {n} on filters.pdf', [f'Note {n}: a filter of order {n + 1}.'])
    return place
