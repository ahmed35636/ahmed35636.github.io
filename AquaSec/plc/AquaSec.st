(* IEC 61131-3 Structured Text. Schedule exactly once per second.
   Non-retained state. Bind only to virtual inputs and indicators. *)
FUNCTION_BLOCK WaterControl
VAR_INPUT
    Level : UINT;
    Seq : UINT;
    Proof : BOOL;
    HighSwitch : BOOL;
    SourceOK : BOOL;
    LocalStop : BOOL;
    ResetPB : BOOL;
    StartPB : BOOL;
END_VAR
VAR_OUTPUT
    Pump : BOOL := FALSE;
    Armed : BOOL := FALSE;
    Active : WORD := 0;
    Latched : WORD := 0;
END_VAR
VAR
    LastSeq : UINT := 0;
    Seen : BOOL := FALSE;
    Repeats : UINT := 0;
    Mismatch : UINT := 0;
    OldReset : BOOL := FALSE;
    OldStart : BOOL := FALSE;
    ResetEdge : BOOL;
    StartEdge : BOOL;
END_VAR
ResetEdge := ResetPB AND NOT OldReset;
StartEdge := StartPB AND NOT OldStart;
OldReset := ResetPB;
OldStart := StartPB;

IF Seen AND (Seq = LastSeq) THEN
    IF Repeats < 3 THEN Repeats := Repeats + 1; END_IF;
ELSE
    Repeats := 0;
END_IF;
Seen := TRUE;
LastSeq := Seq;
IF Proof <> Pump THEN
    IF Mismatch < 2 THEN Mismatch := Mismatch + 1; END_IF;
ELSE
    Mismatch := 0;
END_IF;

Active := 0;
IF HighSwitch OR ((Level >= 900) AND (Level <= 1000)) THEN Active := Active OR WORD#1; END_IF;
IF Level > 1000 THEN Active := Active OR WORD#2; END_IF;
IF Repeats >= 3 THEN Active := Active OR WORD#4; END_IF;
IF NOT SourceOK THEN Active := Active OR WORD#8; END_IF;
IF Mismatch >= 2 THEN Active := Active OR WORD#16; END_IF;
IF LocalStop THEN Active := Active OR WORD#32; END_IF;

Latched := Latched OR Active;
IF Latched <> 0 THEN
    Armed := FALSE;
    Pump := FALSE;
    IF ResetEdge AND (Active = 0) AND (Level <= 800) AND NOT Proof AND (Repeats = 0) THEN
        Latched := 0;
    END_IF;
ELSIF StartEdge AND NOT ResetPB AND (Repeats = 0) AND NOT Proof THEN
    Armed := TRUE;
END_IF;
IF (NOT Armed) OR (Level >= 750) THEN
    Pump := FALSE;
ELSIF Level <= 350 THEN
    Pump := TRUE;
END_IF;
END_FUNCTION_BLOCK

PROGRAM VirtualIO
VAR
    Loop101 : WaterControl;
    LevelIn AT %IW0 : UINT;
    SequenceIn AT %IW1 : UINT;
    FeedbackIn AT %IX0.0 : BOOL;
    HighIn AT %IX0.1 : BOOL;
    SourceIn AT %IX0.2 : BOOL;
    StopIn AT %IX0.3 : BOOL;
    ResetIn AT %IX0.4 : BOOL;
    StartIn AT %IX0.5 : BOOL;
    PumpLamp AT %QX0.0 : BOOL;
    ArmedLamp AT %QX0.1 : BOOL;
    TripWord AT %QW0 : WORD;
    ActiveWord AT %QW1 : WORD;
END_VAR
Loop101(Level := LevelIn, Seq := SequenceIn, Proof := FeedbackIn,
        HighSwitch := HighIn, SourceOK := SourceIn, LocalStop := StopIn,
        ResetPB := ResetIn, StartPB := StartIn);
PumpLamp := Loop101.Pump;
ArmedLamp := Loop101.Armed;
TripWord := Loop101.Latched;
ActiveWord := Loop101.Active;
END_PROGRAM

CONFIGURATION Bench
    RESOURCE Virtual ON PLC
        TASK ScanTask(INTERVAL := T#1s, PRIORITY := 0);
        PROGRAM Station WITH ScanTask : VirtualIO;
    END_RESOURCE
END_CONFIGURATION
