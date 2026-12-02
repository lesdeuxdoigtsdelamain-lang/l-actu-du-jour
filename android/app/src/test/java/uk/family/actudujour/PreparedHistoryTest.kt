package uk.family.actudujour

import kotlinx.serialization.encodeToString
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant
import java.time.LocalDate

class PreparedHistoryTest {
    private val before=Instant.parse("2026-12-01T22:00:00Z")
    private val source=ExtraSource("Source de test","https://www.gov.uk/test")
    private fun note(day:String)=HistoryNote(day,"1900-"+day.substring(5),listOf(
        "Cette notice sert exclusivement à tester le passage entre deux dates.",
        "Elle ne constitue pas le récit d’un événement historique réel."),listOf(source))
    private fun feed()=PreparedHistory(1,"2026-12-01T17:10:00Z",listOf(note("2026-12-01"),note("2026-12-02")))
    private fun raw(f:PreparedHistory)=wire.encodeToString(f).encodeToByteArray()

    @Test fun tomorrowCanBeDownloadedButIsOnlyShownAfterLondonMidnightWithoutASecondFetch() {
        val downloaded=parsePreparedHistory(raw(feed()),before)
        assertEquals(2,downloaded.history.size)
        val dec1=LocalDate.parse("2026-12-01")
        assertNull(preparedHistoryFor(downloaded,"2026-12-02",dec1))
        val atMidnight=Instant.parse("2026-12-02T00:00:00Z").atZone(london).toLocalDate()
        assertEquals("2026-12-02",preparedHistoryFor(downloaded,atMidnight.toString(),atMidnight)?.editionDate)
        val visible=selectSupplements(null,null,null,emptyList(),emptyList(),atMidnight.toString(),
            atMidnight,true,downloaded)
        assertEquals("2026-12-02",visible.history?.editionDate)
    }

    @Test fun summerClockUsesLondonDateAndAnArchiveNeverShowsItsNextDay() {
        val prepared=PreparedHistory(1,"2027-07-01T17:00:00Z",
            listOf(note("2027-07-01"),note("2027-07-02")))
        val downloaded=parsePreparedHistory(raw(prepared),Instant.parse("2027-07-01T22:59:00Z"))
        assertNull(preparedHistoryFor(downloaded,"2027-07-02",LocalDate.parse("2027-07-01")))
        val today=Instant.parse("2027-07-01T23:00:00Z").atZone(london).toLocalDate()
        assertEquals("2027-07-02",preparedHistoryFor(downloaded,today.toString(),today)?.editionDate)
        val archived=selectSupplements(null,null,null,emptyList(),emptyList(),"2027-07-01",today,
            allowDatedFallback=false,preparedHistory=downloaded)
        assertEquals("2027-07-01",archived.history?.editionDate)
        assertNull(preparedHistoryFor(downloaded,"2027-07-01",today.plusDays(7)))
    }

    @Test fun onlyCurrentOrNextPublicationDayIsAcceptedWithStrictSourcesAndTimestamps() {
        fun reject(value:PreparedHistory) {
            assertThrows(RuntimeException::class.java) { parsePreparedHistory(raw(value),before) }
        }
        reject(feed().copy(schemaVersion=2))
        reject(feed().copy(updatedAt="2026-12-01T22:06:00Z"))
        reject(feed().copy(updatedAt="2026-12-01T17:00:00"))
        reject(feed().copy(history=emptyList()))
        reject(feed().copy(history=listOf(note("2026-11-30"))))
        reject(feed().copy(history=listOf(note("2026-12-03"))))
        reject(feed().copy(history=listOf(note("2026-12-01"),note("2026-12-01"))))
        reject(feed().copy(history=listOf(note("2026-12-01"),note("2026-12-02"),note("2026-12-03"))))
        reject(feed().copy(history=listOf(note("2026-12-02").copy(eventDate="1900-12-01"))))
        reject(feed().copy(history=listOf(note("2026-12-02").copy(sources=listOf(source.copy(url="https://localhost/test"))))))
        assertThrows(RuntimeException::class.java) {
            parsePreparedHistory(raw(feed()).decodeToString().replace("\"schema_version\":1",
                "\"schema_version\":1,\"unknown\":true").encodeToByteArray(),before)
        }
    }

    @Test fun aNewCurrentPublicationReplacesPreparationWhileDatedFallbackExcludesFutureNotes() {
        val current=note("2026-12-02").copy(lines=listOf("La note reçue a été corrigée.","Ce texte reste une donnée de test."))
        val today=LocalDate.parse("2026-12-02")
        val extras=Extras(1,"2026-12-02T17:00:00Z",emptyList(),listOf(current))
        val selected=selectSupplements(extras,null,null,emptyList(),emptyList(),today.toString(),today,true,feed())
        assertEquals(current,selected.history)
        val yesterday=LocalDate.parse("2026-12-01")
        val onlyTomorrow=feed().copy(history=listOf(note("2026-12-02")))
        val nothing=selectSupplements(null,null,null,emptyList(),emptyList(),yesterday.toString(),yesterday,true,onlyTomorrow)
        assertNull(nothing.history)
    }
}
