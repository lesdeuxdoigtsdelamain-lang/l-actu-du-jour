package uk.family.actudujour

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant
import java.time.LocalDate

class SupplementsTest {
    private val now=Instant.parse("2026-12-02T00:14:00Z")
    private val today=now.atZone(london).toLocalDate()
    private fun resource(name:String)=requireNotNull(javaClass.getResourceAsStream("/$name")) {
        "The reviewed corpus must be copied into both the APK and the test resources."
    }.use { it.readBytes() }
    private val hadiths by lazy { parseReviewedHadiths(resource("hadith-reviewed.json"),now) }
    private val portraits by lazy { parseReviewedPortraits(resource("portraits-reviewed.json"),now) }
    private val source=ExtraSource("Source de test","https://www.gov.uk/test")
    private fun history(day:String)=HistoryNote(day,"1900-"+day.substring(5),listOf(
        "Cette première phrase vérifie uniquement le comportement des données de test.",
        "Cette seconde phrase représente une notice technique et aucune histoire réelle."),listOf(source))
    private fun staleExtras()=Extras(1,"2026-12-01T22:47:48Z",emptyList(),listOf(history("2026-12-01")))
    private fun staleHadith()=HadithFeed(1,"2026-12-01T22:47:54Z",
        listOf(requireNotNull(reviewedHadithFor(hadiths,"2026-12-01",today))))
    private fun stalePortraits()=PortraitFeed(1,"2026-12-01T22:47:54Z",
        listOf(requireNotNull(reviewedPortraitFor(portraits,"2026-12-01",today))))
    private fun choose(extras:Extras?=null,h:HadithFeed?=null,p:PortraitFeed?=null,
        date:String=today.toString(),fallback:Boolean=true,ready:PreparedHistory?=null)=
        selectSupplements(extras,h,p,hadiths,portraits,date,today,fallback,ready)

    @Test fun allReviewedEntriesAreValidReadableAndAvailableWithoutNetworkOrSavedFiles() {
        assertEquals(30,hadiths.size)
        assertEquals(24,portraits.size)
        val selected=choose()
        assertNull(selected.history)
        assertEquals("hadith-sincere-advice",selected.hadith?.id)
        assertEquals("portrait-khabbab-ibn-al-aratt",selected.portrait?.id)
        assertEquals(today.toString(),selected.hadith?.editionDate)
        assertEquals(today.toString(),selected.portrait?.editionDate)
        assertEquals(2,hadithExplanationParagraphs(requireNotNull(selected.hadith).explanationFr).size)
        assertTrue(estimatedReadingMinutes(null,selected)>0)
    }

    @Test fun midnightKeepsRealHistoryDateAndSelectsTodaysReviewedReligion() {
        val selected=choose(staleExtras(),staleHadith(),stalePortraits())
        assertEquals("2026-12-02",selected.requestedDate)
        assertEquals("2026-12-01",selected.history?.editionDate)
        assertEquals("2026-12-02",selected.hadith?.editionDate)
        assertEquals("2026-12-02",selected.portrait?.editionDate)
        assertNotEquals(staleHadith().hadiths.single().id,selected.hadith?.id)
        assertNotEquals(stalePortraits().portraits.single().id,selected.portrait?.id)
    }

    @Test fun archivedDatesStayExactEvenWhenCurrentContentOrFallbackAreAvailable() {
        val archived=choose(staleExtras(),staleHadith(),stalePortraits(),date="2026-12-01",fallback=false)
        assertEquals("2026-12-01",archived.history?.editionDate)
        assertEquals("hadith-small-kindness",archived.hadith?.id)
        assertEquals("portrait-musab-ibn-umayr",archived.portrait?.id)
        val absent=choose(staleExtras(),staleHadith(),stalePortraits(),date="2026-11-30")
        assertNull(absent.history)
        assertEquals("2026-11-30",absent.hadith?.editionDate)
        assertEquals("2026-11-30",absent.portrait?.editionDate)
        for(date in listOf("2026-12-03","2026-11-25","2026-2-02","2026-02-30")) {
            val invalid=choose(staleExtras(),staleHadith(),stalePortraits(),date=date)
            assertNull(invalid.history);assertNull(invalid.hadith);assertNull(invalid.portrait)
        }
    }

    @Test fun currentDatedServerNotesTakePriorityOverTheOfflineSelection() {
        val local=requireNotNull(reviewedHadithFor(hadiths,today.toString(),today))
        val revised=local.copy(explanationFr="Une explication de test corrigée dans la publication reçue du serveur.")
        val localPortrait=requireNotNull(reviewedPortraitFor(portraits,today.toString(),today))
        val revisedPortrait=localPortrait.copy(nameFr=localPortrait.nameFr+" — notice revue")
        val h=validHadith(HadithFeed(1,now.toString(),listOf(revised)),now)
        val p=validPortraits(PortraitFeed(1,now.toString(),listOf(revisedPortrait)),now)
        val current=staleExtras().copy(updatedAt=now.toString(),history=listOf(history(today.toString())))
        val selected=choose(current,h,p)
        assertEquals(revised,selected.hadith)
        assertEquals(revisedPortrait,selected.portrait)
        assertEquals(today.toString(),selected.history?.editionDate)
    }

    @Test fun independentPythonRotationExamplesIncludeLeapDayAndNegativePortraitOffsets() {
        // Expected IDs are taken from Python note_for_day on these exact dates.
        val cases=listOf(
            Triple("2026-11-28","hadith-respect-others-seat","portrait-shuhda-al-katiba"),
            Triple("2026-11-29","hadith-not-deprived-of-kindness","portrait-al-arqam"),
            Triple("2026-11-30","hadith-intentions","portrait-umm-atiyya"),
            Triple("2026-12-01","hadith-small-kindness","portrait-musab-ibn-umayr"),
            Triple("2026-12-02","hadith-sincere-advice","portrait-khabbab-ibn-al-aratt"),
            Triple("2027-03-28","hadith-respect-others-seat","portrait-shuhda-al-katiba"),
            Triple("2028-02-29","hadith-five-pillars","portrait-umm-atiyya"))
        for((date,h,p) in cases) {
            val day=LocalDate.parse(date)
            assertEquals(h,reviewedHadithFor(hadiths,date,day)?.id)
            assertEquals(p,reviewedPortraitFor(portraits,date,day)?.id)
        }
    }

    @Test fun completeCyclesHaveNoRepeatedPersonOrHadithAndUseLondonSummerDate() {
        val hadithCycle=(0L until 30L).map { offset ->
            val day=today.plusDays(offset)
            reviewedHadithFor(hadiths,day.toString(),day)?.id
        }
        val portraitCycle=(0L until 24L).map { offset ->
            val day=today.plusDays(offset)
            reviewedPortraitFor(portraits,day.toString(),day)?.id
        }
        assertEquals(30,hadithCycle.distinct().size)
        assertEquals(24,portraitCycle.distinct().size)
        val summer=Instant.parse("2027-07-01T23:30:00Z").atZone(london).toLocalDate()
        assertEquals("2027-07-02",summer.toString())
        assertEquals("hadith-quran-learning",reviewedHadithFor(hadiths,summer.toString(),summer)?.id)
        assertEquals("portrait-shuhda-al-katiba",reviewedPortraitFor(portraits,summer.toString(),summer)?.id)
    }

    @Test fun malformedOrFutureCorporaCannotBecomeOfflineContent() {
        val document=wire.parseToJsonElement(resource("hadith-reviewed.json").decodeToString()).jsonObject
        fun reject(update:Map<String,kotlinx.serialization.json.JsonElement>) {
            assertThrows(RuntimeException::class.java) {
                parseReviewedHadiths(JsonObject(document+update).toString().encodeToByteArray(),now)
            }
        }
        reject(mapOf("schema_version" to JsonPrimitive(2)))
        reject(mapOf("reviewed_at" to JsonPrimitive("2026-12-03")))
        reject(mapOf("extra_unreviewed" to JsonPrimitive("unexpected")))
        val entries=document.getValue("entries").jsonArray
        reject(mapOf("entries" to JsonArray(List(7) { entries.first() })))
        reject(mapOf("entries" to JsonArray(entries.mapIndexed { i,value ->
            if(i==0) JsonObject(value.jsonObject+("edition_date" to JsonPrimitive("2026-12-02"))) else value
        })))
        val unsafe=resource("portraits-reviewed.json").decodeToString()
            .replace("islamweb.net","example.org")
        assertThrows(RuntimeException::class.java) { parseReviewedPortraits(unsafe.encodeToByteArray(),now) }
    }

    @Test fun oversizedOrFutureServerResponsesCannotDisableTheReviewedFallback() {
        val tooMany=HadithFeed(1,now.toString(),List(14) { offset ->
            hadiths[offset].copy(editionDate=today.minusDays(offset.toLong()).toString())
        })
        val rejected=runCatching { parseHadith(wire.encodeToString(tooMany).encodeToByteArray(),now) }.getOrNull()
        assertNull(rejected)
        val selected=choose(h=rejected)
        assertEquals("hadith-sincere-advice",selected.hadith?.id)
        val future=PortraitFeed(1,now.toString(),listOf(portraits[0].copy(editionDate="2026-12-03")))
        assertThrows(RuntimeException::class.java) { validPortraits(future,now) }
        assertEquals("portrait-khabbab-ibn-al-aratt",choose().portrait?.id)
    }

    @Test fun displayedReadingTimeCountsTextOnceAcrossArticlesAndSupplements() {
        val article=Article("test-article-1234","Monde","Titre technique pour les tests",
            listOf(List(50) {"mot"}.joinToString(" "),List(50) {"mot"}.joinToString(" ")),
            sources=listOf(SourceRef("Test","https://www.gov.uk/test","fr",now.toString())),wordCount=100,minutes=1)
        val edition=Edition(1,"2026-12-02-fr-FR","2026-12-02",now.toString(),"fr-FR",
            "Europe/London","complete",6,List(6) { article.copy(id="test-article-123$it") })
        val empty=DailySupplements(today.toString(),null,null,null)
        assertEquals(4,estimatedReadingMinutes(edition,empty)) // 600 words; not six rounded article minutes.
        assertEquals(0,estimatedReadingMinutes(null,empty))
        assertTrue(estimatedReadingMinutes(edition,choose())>estimatedReadingMinutes(edition,empty))
        val nearly=valid(edition.copy(status="partielle",articles=listOf(article.copy(wordCount=170,
            paragraphs=List(2) { List(85) { "mot" }.joinToString(" ") })),minutes=1))
        assertEquals(1,estimatedReadingMinutes(nearly,empty))
        assertEquals(2,estimatedReadingMinutes(nearly,empty.copy(history=history(today.toString()))))
    }

    @Test fun historyLoadingAndFailuresRemainExplicitAndIndependent() {
        assertEquals(SupplementFetchState.Loading,historyFetchState(SupplementFetchState.Loading,SupplementFetchState.Failed))
        assertEquals(SupplementFetchState.Failed,historyFetchState(SupplementFetchState.Failed,SupplementFetchState.Failed))
        assertEquals(SupplementFetchState.Ready,historyFetchState(SupplementFetchState.Ready,SupplementFetchState.Failed))
        assertEquals(SupplementFetchState.Idle,historyFetchState(SupplementFetchState.Idle,SupplementFetchState.Idle))
    }
}
