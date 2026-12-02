package uk.family.actudujour

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.CancellationException
import java.time.Instant
import androidx.compose.runtime.mutableStateOf

class NewsViewModel(app: Application):AndroidViewModel(app) {
    val repo=NewsRepository(app)
    val editions=repo.editions
    val extras=repo.extras
    val preparedHistory=repo.preparedHistory
    val hadith=repo.hadith
    val portraits=repo.portraits
    val extrasFetchState=mutableStateOf(SupplementFetchState.Idle)
    val preparedHistoryFetchState=mutableStateOf(SupplementFetchState.Idle)
    val hadithFetchState=mutableStateOf(SupplementFetchState.Idle)
    val portraitsFetchState=mutableStateOf(SupplementFetchState.Idle)
    val clock=mutableStateOf(Instant.now())
    private var refreshingExtras=false
    private var refreshingPreparedHistory=false
    private var lastPreparedHistoryCheck:Instant?=null
    private var refreshingHadith=false
    private var lastHadithCheck:Instant?=null
    private var refreshingPortraits=false
    private var lastPortraitsCheck:Instant?=null
    val readIds=repo.readIds
    val working=mutableStateOf(false)
    val message=mutableStateOf("")
    val theme=mutableStateOf(repo.theme())
    val font=mutableStateOf(repo.fontSize())
    fun tick() { clock.value=Instant.now() }
    fun refreshPreparedHistory(force:Boolean=false) {
        val now=clock.value
        val today=now.atZone(london).toLocalDate()
        val last=lastPreparedHistoryCheck
        val interval=if(preparedHistoryFor(preparedHistory.value,today.toString(),today)==null)60L else 900L
        if(refreshingPreparedHistory || (!force && last!=null &&
                last.atZone(london).toLocalDate()==today && now.isBefore(last.plusSeconds(interval))))return
        refreshingPreparedHistory=true
        preparedHistoryFetchState.value=SupplementFetchState.Loading
        lastPreparedHistoryCheck=now
        viewModelScope.launch {
            try { repo.refreshPreparedHistory();preparedHistoryFetchState.value=SupplementFetchState.Ready }
            catch(e:CancellationException) { throw e }
            catch(_:Exception) { preparedHistoryFetchState.value=SupplementFetchState.Failed }
            finally { refreshingPreparedHistory=false;tick() }
        }
    }
    fun refreshHadith(force:Boolean=false) {
        val now=clock.value
        val today=now.atZone(london).toLocalDate()
        val last=lastHadithCheck
        // Daily notes need fewer requests than alerts. Recheck immediately when
        // the London date changes, or each minute until today's note arrives.
        val interval=if(hadithFor(hadith.value,today.toString(),today)==null)60L else 900L
        if(refreshingHadith || (!force && last!=null &&
                last.atZone(london).toLocalDate()==today && now.isBefore(last.plusSeconds(interval))))return
        refreshingHadith=true
        hadithFetchState.value=SupplementFetchState.Loading
        lastHadithCheck=now
        viewModelScope.launch {
            try { repo.refreshHadith();hadithFetchState.value=SupplementFetchState.Ready }
            catch(e:CancellationException) { throw e }
            catch(_:Exception) { hadithFetchState.value=SupplementFetchState.Failed }
            finally { refreshingHadith=false;tick() }
        }
    }
    fun refreshPortraits(force:Boolean=false) {
        val now=clock.value
        val today=now.atZone(london).toLocalDate()
        val last=lastPortraitsCheck
        val interval=if(portraitFor(portraits.value,today.toString(),today)==null)60L else 900L
        if(refreshingPortraits || (!force && last!=null &&
                last.atZone(london).toLocalDate()==today && now.isBefore(last.plusSeconds(interval))))return
        refreshingPortraits=true
        portraitsFetchState.value=SupplementFetchState.Loading
        lastPortraitsCheck=now
        viewModelScope.launch {
            try { repo.refreshPortraits();portraitsFetchState.value=SupplementFetchState.Ready }
            catch(e:CancellationException) { throw e }
            catch(_:Exception) { portraitsFetchState.value=SupplementFetchState.Failed }
            finally { refreshingPortraits=false;tick() }
        }
    }
    fun refreshExtras(forceSupplements:Boolean=false) {
        tick()
        refreshPreparedHistory(forceSupplements)
        refreshHadith(forceSupplements)
        refreshPortraits(forceSupplements)
        if(refreshingExtras)return
        refreshingExtras=true
        extrasFetchState.value=SupplementFetchState.Loading
        viewModelScope.launch {
            try { repo.refreshExtras();extrasFetchState.value=SupplementFetchState.Ready }
            catch(e:CancellationException) { throw e }
            catch(_:Exception) { extrasFetchState.value=SupplementFetchState.Failed }
            finally { refreshingExtras=false;tick() }
        }
    }
    fun refresh() {
        refreshExtras(forceSupplements=true)
        if(working.value)return
        working.value=true
        viewModelScope.launch {
            try {
                val changed=repo.refresh()
                message.value=if(changed)"Nouvelle édition téléchargée" else "Journal à jour"
            } catch(e:CancellationException) {
                throw e
            } catch(e:Exception) {
                message.value=if(editions.value.isNotEmpty()) "Hors ligne : lecture des éditions enregistrées"
                    else "Journal indisponible. Vérifie la connexion et la publication GitHub."
            } finally {working.value=false}
        }
    }
    fun toggleRead(id:String)=repo.toggleRead(id)
    fun setTheme(t:String) {theme.value=t;repo.saveTheme(t)}
    fun setFont(f:Float) {font.value=f;repo.saveFont(f)}
}
