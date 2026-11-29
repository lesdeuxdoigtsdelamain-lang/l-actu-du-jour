package uk.family.actudujour

import kotlinx.serialization.encodeToString
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant
import java.time.LocalDate

class PortraitsTest {
    private val now=Instant.parse("2026-11-29T18:00:00Z")
    private val source=HadithSource("Bibliothèque de test","Auteur de test",
        "https://www.islamweb.net/ar/library/test-fixture","ar")
    // Purely technical fixtures: no invented biography is presented as history.
    private val note=PortraitNote("portrait-test-1234","2026-11-29","Personnage fictif de test",
        "اسم اصطناعي للاختبار","Période fictive du test",
        List(5) { "La phrase de test numéro $it vérifie uniquement le contrat du logiciel." },listOf(source))
    private fun feed()=PortraitFeed(1,"2026-11-29T17:59:00Z",listOf(note))
    private fun raw(value:PortraitFeed)=wire.encodeToString(value).encodeToByteArray()
    private fun rejects(value:PortraitFeed) {
        assertThrows(RuntimeException::class.java) { parsePortraits(raw(value),now) }
    }

    @Test fun parsesTheIndependentPortraitWithoutChangingOtherContracts() {
        assertEquals(feed(),parsePortraits(raw(feed()),now))
        assertThrows(RuntimeException::class.java) { parseHadith(raw(feed()),now) }
        assertThrows(RuntimeException::class.java) { parseEdition(raw(feed())) }
        assertThrows(RuntimeException::class.java) {
            parsePortraits(raw(feed()).decodeToString().replace("\"schema_version\":1",
                "\"schema_version\":1,\"unreviewed\":true").encodeToByteArray(),now)
        }
    }

    @Test fun allowsOnlyArabicAuthoredBookPagesOrReviewedOfficialSources() {
        for(url in listOf("https://islamweb.net/ar/library/test","https://binbaz.org.sa/test/fixture")) {
            val updated=feed().copy(portraits=listOf(note.copy(sources=listOf(source.copy(url=url)))))
            assertEquals(updated,parsePortraits(raw(updated),now))
        }
        for(url in listOf("http://www.islamweb.net/ar/library/test",
            "https://www.islamweb.net/ar/article/test","https://www.islamweb.net/",
            "https://www.islamweb.net.evil.example/ar/library/test",
            "https://www.islamweb.net@evil.example/ar/library/test",
            "https://www.islamweb.net:8443/ar/library/test","https://binbaz.org.sa/")) {
            rejects(feed().copy(portraits=listOf(note.copy(sources=listOf(source.copy(url=url))))))
        }
        rejects(feed().copy(portraits=listOf(note.copy(sources=listOf(source.copy(language="fr"))))))
        rejects(feed().copy(portraits=listOf(note.copy(sources=listOf(source,source)))))
        rejects(feed().copy(portraits=listOf(note.copy(sources=emptyList()))))
    }

    @Test fun rejectsUnboundedRepetitiveOrNonArabicBiographicalData() {
        for(invalid in listOf(note.copy(nameAr="A Latin name"),note.copy(nameAr="١٢٣٤"),
            note.copy(nameFr="<b>Un nom</b>"),note.copy(periodFr="Période \u202e masquée"),
            note.copy(lines=note.lines.take(4)),note.copy(lines=List(7) { note.lines.first() }),
            note.copy(lines=List(5) { note.lines.first() }),
            note.copy(lines=listOf(note.lines[0],note.lines[0].uppercase(),*note.lines.drop(2).toTypedArray())),
            note.copy(lines=note.lines.map { "$it\nUne nouvelle ligne" }),
            note.copy(lines=note.lines.map { "x".repeat(261) }),
            note.copy(lines=List(5) { "$it bref" }),
            note.copy(lines=List(5) { index -> List(29) { "mot$index" }.joinToString(" ") }))) {
            rejects(feed().copy(portraits=listOf(invalid)))
        }
    }

    @Test fun keepsSevenUniquePortraitsAndDatesWithoutShowingFutureData() {
        val seven=feed().copy(portraits=List(7) { offset ->
            note.copy(id="portrait-test-000$offset",
                editionDate=LocalDate.parse(note.editionDate).minusDays(offset.toLong()).toString())
        })
        assertEquals(7,parsePortraits(raw(seven),now).portraits.size)
        rejects(feed().copy(portraits=emptyList()))
        rejects(feed().copy(portraits=listOf(note,note.copy(id="portrait-other-1234"))))
        rejects(feed().copy(portraits=listOf(note,note.copy(editionDate="2026-11-28"))))
        for(day in listOf("2026-11-22","2026-11-30","2026-1-29","2026-02-30")) {
            rejects(feed().copy(portraits=listOf(note.copy(editionDate=day))))
        }
        rejects(feed().copy(updatedAt="2026-11-29T18:06:00Z"))
        rejects(feed().copy(updatedAt="2026-11-29T18:00:00"))
        rejects(feed().copy(schemaVersion=2))
    }

    @Test fun midnightAndArchivesNeverRelabelAnOldPortrait() {
        val today=LocalDate.parse(note.editionDate)
        assertEquals(note,portraitFor(feed(),today.toString(),today))
        assertNull(portraitFor(feed(),today.plusDays(1).toString(),today.plusDays(1)))
        assertEquals(note,portraitFor(feed(),today.toString(),today.plusDays(1)))
        assertNull(portraitFor(feed(),today.toString(),today.plusDays(7)))
        assertNull(portraitFor(feed(),today.toString(),today.minusDays(1)))
        assertNull(portraitFor(null,today.toString(),today))
        val summer=feed().copy(updatedAt="2026-07-01T23:29:00Z",
            portraits=listOf(note.copy(editionDate="2026-07-02")))
        assertEquals("2026-07-02",parsePortraits(raw(summer),Instant.parse("2026-07-01T23:30:00Z"))
            .portraits.single().editionDate)
    }
}
