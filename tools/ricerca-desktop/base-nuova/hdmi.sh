# HackMate (F44b): letto da prova.sh nella parte suono quando nel disco c'è nuc-audio-hdmi.sh (parti suono-...-hdmi).
# Lo script dell'aiuto a distanza dentro macOS come lo lancia chi sta al PC (root, come con sudo), con i riavvii:
# fase 1 guarda le uscite audio, «stato», «spegni» e si spegne (la prova riaccende da freddo); 2 controlla che l'uscita HDMI
# non ci sia più e che il Realtek resti, «stato», «accendi» e si spegne; 3 controlla che sia tornato tutto com'era e va
# avanti con pannelli e Meteo. Le uscite si leggono da system_profiler (i nomi dei dispositivi di Core Audio).
S=$Q/nuc-audio-hdmi.sh; f=$(cat $Q/fase-hdmi 2>/dev/null || echo 1)
uscite() { /usr/sbin/system_profiler SPAudioDataType 2>/dev/null | awk '/^        [^ ].*:$/ {sub(/^ +/, ""); sub(/:$/, ""); print}' | sort | tr '\n' ',' | sed 's/,$//'; }
hdmi_reg() { /usr/sbin/ioreg -w0 -r -l -c IOAudioHDAController 2>/dev/null | grep -o '"IOAudioHDA\(HDMI\|GraphicsWait\|IntelHDMI\)" = "[^"]*"' | cut -c1-160 | tr '\n' ';'; }
segna() { echo "$1" > $Q/fase-hdmi; /bin/sync; echo "HMLBN RIACCENDIMI (fase $1) a $(dall) s"; /sbin/shutdown -h now; sleep 900; }
u=$(uscite); r=$(hdmi_reg)
echo "HMLBN hdmi fase $f: uscite «$u»"; echo "HMLBN hdmi fase $f: IOAudioHDA «$r»"
/usr/sbin/diskutil list 2>&1 | grep -E 'EFI|/dev/' | cut -c1-120 | p hdmi-dischi
case $f in
1) echo "$u" > $Q/uscite-1
   case $r in *'"IOAudioHDAHDMI"'*) echo "HMLBN ESITO hdmi prima: IOAudioHDA ha l'audio HDMI SI" ;; *) echo "HMLBN ESITO hdmi prima: IOAudioHDA ha l'audio HDMI NO" ;; esac
   sh $S stato 2>&1 | p hdmi-stato1
   sh $S stato 2>&1 | grep -q "^Adesso l'audio HDMI è acceso" && echo "HMLBN ESITO hdmi stato prima: acceso SI" || echo "HMLBN ESITO hdmi stato prima: acceso NO"
   sh $S spegni 2>&1 | p hdmi-spegni
   [ -f /Users/Shared/HackMate/xkc.bin.prima-audio-hdmi ] && echo "HMLBN ESITO hdmi copia della collezione in /Users/Shared SI" || echo "HMLBN ESITO hdmi copia della collezione in /Users/Shared NO"
   segna 2 ;;
2) echo "$u" > $Q/uscite-2; u1=$(cat $Q/uscite-1)
   case $r in *'"IOAudioHDAHDMI"'*) echo "HMLBN ESITO hdmi spento: nessuna uscita HDMI in IOAudioHDA NO" ;; *) echo "HMLBN ESITO hdmi spento: nessuna uscita HDMI in IOAudioHDA SI" ;; esac
   n1=$(echo "$u1" | tr ',' '\n' | grep -c .); n2=$(echo "$u" | tr ',' '\n' | grep -c .)
   [ "$n2" -ge 1 ] && [ "$n2" -lt "$n1" ] && echo "HMLBN ESITO hdmi spento: uscite da $n1 a $n2, il Realtek resta SI" || echo "HMLBN ESITO hdmi spento: uscite da $n1 a $n2, il Realtek resta NO"
   sh $S stato 2>&1 | p hdmi-stato2
   sh $S stato 2>&1 | grep -q "^Adesso l'audio HDMI è spento" && echo "HMLBN ESITO hdmi stato dopo spegni: spento SI" || echo "HMLBN ESITO hdmi stato dopo spegni: spento NO"
   sh $S accendi 2>&1 | p hdmi-accendi
   segna 3 ;;
*) u1=$(cat $Q/uscite-1)
   [ "$u" = "$u1" ] && echo "HMLBN ESITO hdmi riacceso: uscite come prima SI" || echo "HMLBN ESITO hdmi riacceso: uscite come prima NO («$u1» e «$u»)"
   case $r in *'"IOAudioHDAHDMI"'*) echo "HMLBN ESITO hdmi riacceso: IOAudioHDA ha di nuovo l'audio HDMI SI" ;; *) echo "HMLBN ESITO hdmi riacceso: IOAudioHDA ha di nuovo l'audio HDMI NO" ;; esac
   sh $S stato 2>&1 | p hdmi-stato3
   sh $S stato 2>&1 | grep -q "^Adesso l'audio HDMI è acceso" && echo "HMLBN ESITO hdmi stato dopo accendi: acceso SI" || echo "HMLBN ESITO hdmi stato dopo accendi: acceso NO" ;;
esac
