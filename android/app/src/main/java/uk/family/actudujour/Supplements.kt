package uk.family.actudujour

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.time.Instant
import java.time.LocalDate

enum class SupplementFetchState { Idle, Loading, Ready, Failed }

fun historyFetchState(current: SupplementFetchState, prepared: SupplementFetchState): SupplementFetchState = when {
    current==SupplementFetchState.Loading || prepared==SupplementFetchState.Loading -> SupplementFetchState.Loading
    current==SupplementFetchState.Failed && prepared==SupplementFetchState.Failed -> SupplementFetchState.Failed
    current==SupplementFetchState.Ready || prepared==SupplementFetchState.Ready -> SupplementFetchState.Ready
    else -> SupplementFetchState.Idle
}

private fun requestedSupplementDay(value: String, today: LocalDate): LocalDate? = runCatching {
    require(value.matches(Regex("\\d{4}-\\d{2}-\\d{2}")))
    val day=LocalDate.parse(value)
    require(day.year in 1..9999 && day.toString()==value)
    require(!day.isAfter(today) && !day.isBefore(today.minusDays(6)))
    day
}.getOrNull()

private fun reviewedEntries(raw: ByteArray, minimum: Int, today: LocalDate): List<JsonObject> {
    val corpus=wire.parseToJsonElement(raw.decodeToString()).jsonObject
    require(corpus.keys==setOf("schema_version", "reviewed_at", "entries"))
    val schema=corpus.getValue("schema_version").jsonPrimitive
    require(!schema.isString && schema.int==1)
    val stamp=corpus.getValue("reviewed_at").jsonPrimitive.content
    val reviewed=LocalDate.parse(stamp)
    require(stamp==reviewed.toString() && reviewed.year in 1..9999 && !reviewed.isAfter(today))
    val entries=corpus.getValue("entries").jsonArray.map { it.jsonObject }
    require(entries.size in minimum..1000)
    require(entries.none { "edition_date" in it })
    return entries
}

/** Validate every bundled entry with the same reader rules as a server note. */
fun parseReviewedHadiths(raw: ByteArray, now: Instant=Instant.now()): List<HadithNote> {
    val today=now.atZone(london).toLocalDate()
    val entries=reviewedEntries(raw,7,today).map {
        wire.decodeFromJsonElement<HadithNote>(JsonObject(it +
            ("edition_date" to JsonPrimitive(today.toString()))))
    }
    require(entries.map { it.id }.distinct().size==entries.size)
    require(entries.map { it.arabic.filter(Char::isLetter) }.distinct().size==entries.size)
    entries.forEach { validHadith(HadithFeed(1,now.toString(),listOf(it)),now) }
    return entries
}

fun parseReviewedPortraits(raw: ByteArray, now: Instant=Instant.now()): List<PortraitNote> {
    val today=now.atZone(london).toLocalDate()
    val entries=reviewedEntries(raw,14,today).map {
        wire.decodeFromJsonElement<PortraitNote>(JsonObject(it +
            ("edition_date" to JsonPrimitive(today.toString()))))
    }
    require(entries.map { it.id }.distinct().size==entries.size)
    require(entries.map { it.nameAr.filter(Char::isLetter) }.distinct().size==entries.size)
    entries.forEach { validPortraits(PortraitFeed(1,now.toString(),listOf(it)),now) }
    return entries
}

/** Python date.toordinal() is epochDay + 719163; keep the server's rotation. */
fun reviewedHadithFor(entries: List<HadithNote>, date: String,
    today: LocalDate=ukToday()): HadithNote? {
    val day=requestedSupplementDay(date,today) ?: return null
    if(entries.isEmpty()) return null
    val index=Math.floorMod(day.toEpochDay()+719163L,entries.size.toLong()).toInt()
    return entries[index].copy(editionDate=date)
}

fun reviewedPortraitFor(entries: List<PortraitNote>, date: String,
    today: LocalDate=ukToday()): PortraitNote? {
    val day=requestedSupplementDay(date,today) ?: return null
    if(entries.isEmpty()) return null
    val start=LocalDate.of(2026,11,29).toEpochDay()
    val index=Math.floorMod(day.toEpochDay()-start,entries.size.toLong()).toInt()
    return entries[index].copy(editionDate=date)
}

data class DailySupplements(
    val requestedDate: String,
    val history: HistoryNote?,
    val hadith: HadithNote?,
    val portrait: PortraitNote?
)

/** An archived date is exact. Only the live view may retain a clearly dated old note. */
fun selectSupplements(extras: Extras?, hadith: HadithFeed?, portraits: PortraitFeed?,
    reviewedHadiths: List<HadithNote>, reviewedPortraits: List<PortraitNote>,
    date: String, today: LocalDate=ukToday(), allowDatedFallback: Boolean=false,
    preparedHistory: PreparedHistory?=null): DailySupplements {
    val day=requestedSupplementDay(date,today)
        ?: return DailySupplements(date,null,null,null)
    val fallback=allowDatedFallback && day==today
    fun retained(stamp: String)=requestedSupplementDay(stamp,today)?.let { !it.isAfter(day) } ?: false
    val history=historyFor(extras,date,today) ?: preparedHistoryFor(preparedHistory,date,today)
        ?: if(fallback) (extras?.history.orEmpty()+preparedHistory?.history.orEmpty())
            .filter { retained(it.editionDate) }.distinctBy { it.editionDate }
            .maxByOrNull { it.editionDate } else null
    val dailyHadith=hadithFor(hadith,date,today) ?: reviewedHadithFor(reviewedHadiths,date,today)
        ?: if(fallback) hadith?.hadiths?.filter { retained(it.editionDate) }
            ?.maxByOrNull { it.editionDate } else null
    val portrait=portraitFor(portraits,date,today) ?: reviewedPortraitFor(reviewedPortraits,date,today)
        ?: if(fallback) portraits?.portraits?.filter { retained(it.editionDate) }
            ?.maxByOrNull { it.editionDate } else null
    return DailySupplements(date,history,dailyHadith,portrait)
}

private fun readingWords(text: String): Int =
    text.trim().split(Regex("[\\s\\p{Z}]+")).count { it.isNotBlank() }

/** Estimate once over the actual visible prose, including the three daily sections. */
fun estimatedReadingMinutes(edition: Edition?, supplements: DailySupplements): Int {
    var words=edition?.articles?.sumOf { it.wordCount } ?: 0
    supplements.history?.let { words+=readingWords(it.lines.joinToString(" ")) }
    supplements.hadith?.let { words+=readingWords(listOf(it.arabic,it.narratorAr,it.referenceAr,
        it.authenticityFr,it.translationFr,it.explanationFr).joinToString(" ")) }
    supplements.portrait?.let { words+=readingWords(listOf(it.nameFr,it.nameAr,it.periodFr,
        it.lines.joinToString(" ")).joinToString(" ")) }
    return if(words==0) 0 else (words+169)/170
}
