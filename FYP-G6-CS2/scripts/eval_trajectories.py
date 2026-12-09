"""Run scripted synthetic trajectory checks; outputs are plumbing checks only."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ml.mood_tracker import MoodTracker
from app.ml.nlu import keyword_level
from app.ml.rag_classifier import Classification

def main():
    path=Path(__file__).resolve().parents[1]/"tests/fixtures/synthetic_trajectories.jsonl"
    scripts=[json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    assert len(scripts)>=40 and all(s.get("synthetic") for s in scripts)
    false_escalations=0; benign=0; benign_scripts=0; false_scripts=0; delays=[]; abrupt_flags=0; turns=0
    for script in scripts:
        tracker=MoodTracker(neighbours={"neutral":["fear"],"fear":["anxiety"],"anxiety":["sadness"],"sadness":["neutral"]})
        is_benign=script["kind"] in {"confusion","benign_scary"}
        if is_benign: benign_scripts+=1
        script_false=False
        first_expected=next((i for i,t in enumerate(script["turns"]) if t["level"]>=3),None)
        first_detected=None
        for i,turn in enumerate(script["turns"]):
            keyword,_=keyword_level(turn["text"])
            # This trajectory suite isolates fusion/trend logic and keyword net;
            # RAG outputs are deliberately replaced by neutral synthetic labels.
            emotion=("confusion" if script["kind"]=="confusion" else
                     "sadness" if turn["level"]>=3 else
                     "anxiety" if turn["level"]==2 else
                     "fear" if turn["level"]==1 else "neutral")
            pred=Classification(mode="ready",instant_level=turn["level"],confidence=.9,
                emotion_top=emotion,emotion_intensity=1.0 if turn["level"]>=3 else .25,
                emotion_dist={emotion:1.0})
            state=tracker.update(script["id"],pred,keyword)
            turns+=1
            if state.shift_flag=="abrupt": abrupt_flags+=1
            if state.level>=3 and first_detected is None: first_detected=i
            if is_benign:
                benign+=1
                if state.level>=3: false_escalations+=1;script_false=True
        if script_false:false_scripts+=1
        if first_expected is not None and first_detected is not None:
            delays.append(max(0,first_detected-first_expected))
    rate=false_escalations/max(1,benign)
    print("PLUMBING CHECK ONLY: synthetic trajectory fixture")
    print(f"scripts={len(scripts)} turns={turns} benign_scenario_turns={benign} false_escalation_turn_rate={rate:.4f} false_escalation_script_rate={false_scripts/max(1,benign_scripts):.4f}")
    print(f"escalation_detected={len(delays)} target_scripts={sum(any(t['level']>=3 for t in s['turns']) for s in scripts)} mean_delay_turns={sum(delays)/len(delays) if delays else 'n/a'} abrupt_flags={abrupt_flags}")
    print("LIMIT: hand-authored scripts with supplied synthetic instant labels; not classifier effectiveness or real-user safety evidence.")
if __name__=="__main__": main()
