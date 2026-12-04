import sys,os,subprocess,numpy as np,collections
sys.path.insert(0,'tools/stt_eval'); sys.path.insert(0,'ai-service')
from ingest import parse_transcript, reference
from metrics import normalize
from modules.live_translate.speech_engine import WhisperEngine
from modules.live_translate.segmenter import iter_utterances
from modules.live_translate.audio_utils import is_high_freq_noise, preprocess_audio_for_stt
D='D:/NCKH_DEmmm/Spec_Driven_Dev/stt_data/bo_do/'
def load(p,a,b):
    r=subprocess.run(['ffmpeg','-v','error','-ss',str(a),'-t',str(b-a),'-i',p,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True,check=True); return np.frombuffer(r.stdout,dtype=np.float32).copy()
e=WhisperEngine(); e.load(); m=e.model
au=load(D+'audio/cutAudio.m4a',0,200)
cat=collections.Counter(); dur=collections.Counter(); words=collections.Counter(); ex=collections.defaultdict(list)
for u in iter_utterances(au):
    r=e.transcribe(u,None)
    if r is not None and getattr(r,'text',''): cat['ok']+=1; dur['ok']+=len(u)/16000; words['ok']+=len(normalize(r.text)); continue
    p=preprocess_audio_for_stt(u); rms=float(np.sqrt(np.mean(p*p))); pk=float(np.max(np.abs(p)))
    if (rms<0.004 and pk<0.012) or is_high_freq_noise(p): c='1_quiet_or_hf_noise'
    elif e._pre_vad_enabled() and not e._has_speech_vad(u,p): c='2_pre_vad_no_speech'
    else: c='3_rejected_inside_decoder'
    # lời thật mà không có cổng nào: giải mã trần
    segs,info=m.transcribe(u,language=None,vad_filter=False,no_speech_threshold=None,beam_size=1,temperature=0.0)
    ss=list(segs); txt=' '.join(s.text.strip() for s in ss); w=len(normalize(txt))
    cat[c]+=1; dur[c]+=len(u)/16000; words[c]+=w
    if len(ex[c])<4 and w>=4: ex[c].append((round(len(u)/16000,1),round(rms,4),info.language,round(info.language_probability,2),[round(s.avg_logprob,2) for s in ss][:3],[round(s.no_speech_prob,2) for s in ss][:3],txt[:70]))
print({k:(cat[k],round(dur[k]),words[k]) for k in sorted(cat)}, ' (utterances, seconds, words a bare decode would have produced)')
for c,v in ex.items():
    print(c)
    for x in v: print('  ',x)
