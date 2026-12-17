(* Companion to WaterControl in ../plc/AquaSec.st.
   Use ONE FC04 block: unit 1, wire offset 12, quantity 8 -> %IW0..%IW7.
   Schedule at 1 s. Internal results only. No physical output mapping.
   A counter that repeats is passed through so the block can detect stale input. *)
PROGRAM BenchMirror
VAR
    Mirror : WaterControl;
    LtWord AT %IW0 : UINT;
    SeqWord AT %IW1 : UINT;
    ProofWord AT %IW2 : UINT;
    HHWord AT %IW3 : UINT;
    SourceWord AT %IW4 : UINT;
    StopWord AT %IW5 : UINT;
    ResetWord AT %IW6 : UINT;
    StartWord AT %IW7 : UINT;
    InvalidImage : BOOL;
    ShadowLamp : BOOL;
    ShadowArmed : BOOL;
    ShadowTrip : WORD;
    ShadowActive : WORD;
END_VAR
InvalidImage := (ProofWord > 1) OR (HHWord > 1) OR (SourceWord > 1)
             OR (StopWord > 1) OR (ResetWord > 1) OR (StartWord > 1);
Mirror(Level := LtWord, Seq := SeqWord, Proof := (ProofWord = 1),
       HighSwitch := (HHWord = 1), SourceOK := (SourceWord = 1),
       LocalStop := (StopWord = 1) OR InvalidImage,
       ResetPB := (ResetWord = 1), StartPB := (StartWord = 1));
ShadowLamp := Mirror.Pump;
ShadowArmed := Mirror.Armed;
ShadowTrip := Mirror.Latched;
ShadowActive := Mirror.Active;
END_PROGRAM
