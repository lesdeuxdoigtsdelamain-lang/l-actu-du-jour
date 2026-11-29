package uk.family.actudujour

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.net.URI
import java.text.Normalizer
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.Locale

@Serializable data class PortraitNote(
    val id: String,
    @SerialName("edition_date") val editionDate: String,
    @SerialName("name_fr") val nameFr: String,
    @SerialName("name_ar") val nameAr: String,
    @SerialName("period_fr") val periodFr: String,
    val lines: List<String>,
    val sources: List<HadithSource>
)
@Serializable data class PortraitFeed(
    @SerialName("schema_version") val schemaVersion: Int,
    @SerialName("updated_at") val updatedAt: String,
    val portraits: List<PortraitNote>
)

private val portraitLibraryHosts=setOf("islamweb.net","www.islamweb.net")

private fun portraitText(value:String,minimum:Int,maximum:Int):Boolean =
    value.length in minimum..maximum && value==value.trim() &&
        value.none { it=='<' || it=='>' || it.isISOControl() || it.category==CharCategory.FORMAT }

private fun portraitDate(value:String):LocalDate {
    require(value.matches(Regex("\\d{4}-\\d{2}-\\d{2}")))
    val day=LocalDate.parse(value)
    require(day.year in 1..9999 && day.toString()==value)
    return day
}

fun validPortraits(feed:PortraitFeed,now:Instant=Instant.now()):PortraitFeed {
    require(feed.schemaVersion==1)
    val updated=OffsetDateTime.parse(feed.updatedAt).toInstant()
    require(!updated.isAfter(now.plusSeconds(300))) { "Portrait daté dans le futur" }
    val publicationDay=updated.atZone(london).toLocalDate()
    val today=now.atZone(london).toLocalDate()
    require(feed.portraits.size in 1..7 &&
        feed.portraits.map { it.editionDate }.distinct().size==feed.portraits.size &&
        feed.portraits.map { it.id }.distinct().size==feed.portraits.size)
    for(note in feed.portraits) {
        val day=portraitDate(note.editionDate)
        require(!day.isAfter(today) && !day.isAfter(publicationDay) &&
            !day.isBefore(publicationDay.minusDays(6)))
        require(note.id.matches(Regex("[a-z0-9_-]{12,64}")))
        require(portraitText(note.nameFr,2,160) && portraitText(note.nameAr,2,160))
        require(note.nameAr.any { it.isLetter() &&
            Character.UnicodeScript.of(it.code)==Character.UnicodeScript.ARABIC })
        require(portraitText(note.periodFr,2,160))
        require(note.lines.size in 5..6 && note.lines.all { portraitText(it,1,260) })
        require(note.lines.joinToString(" ").split(Regex("[\\s\\p{Z}]+")).size in 40..120)
        require(note.lines.map { Normalizer.normalize(it,Normalizer.Form.NFKC).lowercase(Locale.ROOT) }
            .distinct().size==note.lines.size)
        require(note.sources.size in 1..3 &&
            note.sources.map { it.url }.distinct().size==note.sources.size)
        for(source in note.sources) {
            require(portraitText(source.publisher,2,90) && portraitText(source.scholar,2,120))
            require(source.language=="ar" && source.url.length<=2048 && safeUrl(source.url))
            val address=URI(source.url)
            val library=address.host in portraitLibraryHosts && address.path.startsWith("/ar/library/")
            val official=address.host=="binbaz.org.sa" &&
                !address.path.isNullOrBlank() && address.path!="/"
            require(library || official)
        }
    }
    return feed
}

fun parsePortraits(raw:ByteArray,now:Instant=Instant.now()):PortraitFeed =
    validPortraits(wire.decodeFromString<PortraitFeed>(raw.decodeToString()),now)

fun portraitFor(feed:PortraitFeed?,date:String,today:LocalDate=ukToday()):PortraitNote? {
    val chosen=runCatching { portraitDate(date) }.getOrNull() ?: return null
    if(chosen.isAfter(today) || chosen.isBefore(today.minusDays(6))) return null
    return feed?.portraits?.firstOrNull { it.editionDate==date }
}
