import sys,os,subprocess,numpy as np,json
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
sets=[('clip1 (0-100s, có tiếng Việt)',load(D+'audio/clipcut1_40.m4a',0,100),*reference(parse_transcript(D+'transcript/cutAduioTrans1_40.docx'))),
      ('cutAudio 0-200s',load(D+'audio/cutAudio.m4a',0,200),*reference([s for s in parse_transcript(D+'transcript/Full Verbatim Transcription.docx') if s.start_s<190]))]
def run(au,retry):
    rec=[]; words=[]; n_retry=0; n_rec=0
    for u in iter_utterances(au):
        rms=float(np.sqrt(np.mean(u**2)))
        r=e.transcribe(u,None); lang=None
        if (r is None or not getattr(r,'text','')) and retry:
            n_retry+=1; cands=[]
            for L in ('en','vi'):
                x=e.transcribe(u,L)
                if x is not None and getattr(x,'text',''): cands.append((x.avg_logprob,L,x))
            if cands: _,lang,r=max(cands,key=lambda c:c[0]); n_rec+=1
        if r is None: continue
        t=verify_and_clean_stt(r,rms=rms,forced_lang=lang,recent_texts=rec[-4:],min_filler_rms=0.02)
        if t: rec.append(t); words+=normalize(t)
    return words,n_retry,n_rec
for name,au,ref,own in sets:
    for retry in (False,True):
        w,nr,nrec=run(au,retry); c=total(count_by_segment(ref,w,own))
        print(f"{name:32} retry={retry!s:5} ref={c.n} hyp={len(w)} del={c.del_rate:.3f} sub={c.sub_rate:.3f} ins={c.ins_rate:.3f} WER={c.wer:.3f}  (đoạn bị loại thử lại: {nr}, cứu được: {nrec})",flush=True)
