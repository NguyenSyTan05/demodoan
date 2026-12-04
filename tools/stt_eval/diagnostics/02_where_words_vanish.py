import sys,os,subprocess,json,numpy as np
sys.path.insert(0,'tools/stt_eval'); sys.path.insert(0,'ai-service')
from ingest import parse_transcript, reference
from metrics import normalize,count_by_segment,total
from modules.live_translate.speech_engine import WhisperEngine
from modules.live_translate.segmenter import iter_utterances
from modules.live_translate.text_filters import verify_and_clean_stt
D='D:/NCKH_DEmmm/Spec_Driven_Dev/stt_data/bo_do/'
def load(p,a,b):
    r=subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',p,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True,check=True); return np.frombuffer(r.stdout,dtype=np.float32).copy()
e=WhisperEngine(); e.load()
segs=[s for s in parse_transcript(D+'transcript/Full Verbatim Transcription.docx') if s.start_s<190]; ref,own=reference(segs)
au=load(D+'audio/cutAudio.m4a',0,200)
tot=len(au)/16000; covered=0; n=0; none=0; raw_w=[]; clean_w=[]; dropped=[]; rec=[]
for u in iter_utterances(au):
    n+=1; covered+=len(u)/16000
    r=e.transcribe(u,None)
    if r is None or not getattr(r,'text',''): none+=1; continue
    rw=normalize(r.text); raw_w+=rw
    t=verify_and_clean_stt(r,rms=float(np.sqrt(np.mean(u**2))),forced_lang=None,recent_texts=rec[-4:],min_filler_rms=0.02)
    if t: rec.append(t); clean_w+=normalize(t)
    else: dropped.append((round(len(u)/16000,1),r.text[:60]))
def dl(words): c=total(count_by_segment(ref,words,own)); return (c.n,len(words),round(c.del_rate,3),round(c.wer,3))
print('audio %.0fs, utterances %d, covered by utterances %.0fs (%.0f%%), engine returned nothing for %d'%(tot,n,covered,100*covered/tot,none))
print('ref,hyp_words,del,wer  RAW(engine output, no filters):',dl(raw_w))
print('ref,hyp_words,del,wer  AFTER verify_and_clean_stt     :',dl(clean_w))
print('utterances dropped by filters:',len(dropped)); print(dropped[:8])
