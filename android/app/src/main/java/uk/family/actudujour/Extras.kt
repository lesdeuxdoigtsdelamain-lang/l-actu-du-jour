package uk.family.actudujour

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime

/** Optional sidecar: the edition contract stays readable by earlier releases. */
@Serializable data class ExtraSource(val publisher: String, val url: String)
@Serializable data class BreakingAlert(
    val id: String,
    val title: String,
    val summary: String,
    @SerialName("published_at") val publishedAt: String,
    @SerialName("expires_at") val expiresAt: String,
    val sources: List<ExtraSource>
)
@Serializable data class HistoryNote(
    @SerialName("edition_date") val editionDate: String,
    @SerialName("event_date") val eventDate: String,
    val lines: List<String>,
    val sources: List<ExtraSource>
)
@Serializable data class Extras(
    @SerialName("schema_version") val schemaVersion: Int,
    @SerialName("updated_at") val updatedAt: String,
    val alerts: List<BreakingAlert>,
    val history: List<HistoryNote>
)
@Serializable data class PreparedHistory(
    @SerialName("schema_version") val schemaVersion: Int,
    @SerialName("updated_at") val updatedAt: String,
    val history: List<HistoryNote>
)

private fun plainText(value: String, minimum: Int, maximum: Int): Boolean =
    value.length in minimum..maximum && value == value.trim() &&
        value.none { it == '<' || it == '>' || it.isISOControl() }

private fun extraDate(value: String): LocalDate {
    require(value.matches(Regex("\\d{4}-\\d{2}-\\d{2}")))
    val day = LocalDate.parse(value)
    require(day.year in 1..9999 && day.toString() == value)
    return day
}

private fun validSources(sources: List<ExtraSource>) {
    require(sources.size in 1..5 && sources.map { it.url }.distinct().size == sources.size)
    require(sources.all { plainText(it.publisher, 2, 90) && it.url.length <= 2048 && safeUrl(it.url) })
}

private fun validHistoryNote(note: HistoryNote, latestDay: LocalDate) {
    val edition=extraDate(note.editionDate)
    val event=extraDate(note.eventDate)
    require(!edition.isAfter(latestDay) && event.isBefore(edition))
    require(event.month==edition.month && event.dayOfMonth==edition.dayOfMonth)
    require(note.lines.size in 2..10 && note.lines.all { plainText(it,1,240) })
    validSources(note.sources)
}

fun validExtras(extras: Extras, now: Instant = Instant.now()): Extras {
    require(extras.schemaVersion == 1)
    val updated = OffsetDateTime.parse(extras.updatedAt).toInstant()
    require(!updated.isAfter(now.plusSeconds(300))) { "Compléments datés dans le futur" }
    require(extras.alerts.size <= 3 && extras.alerts.map { it.id }.distinct().size == extras.alerts.size)
    for (alert in extras.alerts) {
        require(plainText(alert.id, 12, 64) && plainText(alert.title, 12, 200))
        require(plainText(alert.summary, 0, 400))
        val published = OffsetDateTime.parse(alert.publishedAt).toInstant()
        val expires = OffsetDateTime.parse(alert.expiresAt).toInstant()
        require(expires.isAfter(published) && Duration.between(published, expires) <= Duration.ofHours(3))
        validSources(alert.sources)
    }
    require(extras.history.size <= 7 && extras.history.map { it.editionDate }.distinct().size == extras.history.size)
    val today = now.atZone(london).toLocalDate()
    for (note in extras.history) {
        // New notes use two/three short sentences; longer cached notes from
        // earlier releases stay readable until their archive dates expire.
        validHistoryNote(note,today)
    }
    return extras
}

fun parseExtras(raw: ByteArray, now: Instant = Instant.now()): Extras =
    validExtras(wire.decodeFromString<Extras>(raw.decodeToString()), now)

/** Tomorrow's verified note may be cached, but remains separate from visible extras. */
fun validPreparedHistory(feed: PreparedHistory, now: Instant=Instant.now()): PreparedHistory {
    require(feed.schemaVersion==1)
    val updated=OffsetDateTime.parse(feed.updatedAt).toInstant()
    require(!updated.isAfter(now.plusSeconds(300)))
    val publicationDay=updated.atZone(london).toLocalDate()
    val permitted=setOf(publicationDay,publicationDay.plusDays(1))
    require(feed.history.size in 1..2 &&
        feed.history.map { it.editionDate }.distinct().size==feed.history.size)
    feed.history.forEach {
        require(extraDate(it.editionDate) in permitted)
        validHistoryNote(it,publicationDay.plusDays(1))
    }
    return feed
}

fun parsePreparedHistory(raw: ByteArray, now: Instant=Instant.now()): PreparedHistory =
    validPreparedHistory(wire.decodeFromString<PreparedHistory>(raw.decodeToString()),now)

fun preparedHistoryFor(feed: PreparedHistory?, date: String,
    today: LocalDate=ukToday()): HistoryNote? {
    val day=runCatching { extraDate(date) }.getOrNull() ?: return null
    if(day.isAfter(today) || day.isBefore(today.minusDays(6))) return null
    return feed?.history?.firstOrNull { it.editionDate==date }
}

/** Apply time filtering at display time, including when the phone is offline. */
fun activeAlerts(extras: Extras?, now: Instant = Instant.now()): List<BreakingAlert> =
    extras?.alerts?.filter {
        !OffsetDateTime.parse(it.publishedAt).toInstant().isAfter(now) &&
            OffsetDateTime.parse(it.expiresAt).toInstant().isAfter(now)
    }.orEmpty().sortedByDescending { OffsetDateTime.parse(it.publishedAt).toInstant() }

fun historyFor(extras: Extras?, date: String, today: LocalDate = ukToday()): HistoryNote? {
    val chosen = runCatching { extraDate(date) }.getOrNull() ?: return null
    if (chosen.isAfter(today) || chosen.isBefore(today.minusDays(6))) return null
    return extras?.history?.firstOrNull { it.editionDate == date }
}
