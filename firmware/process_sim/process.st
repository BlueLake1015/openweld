(* SPDX-License-Identifier: Apache-2.0
   Offline RI Standard handshake exercise. No located variables or device bindings.
   One invocation per synthetic 10 ms PLC cycle. A fault requires a new instance. *)
FUNCTION_BLOCK OW_Process
VAR_INPUT
    Rx : ARRAY [0..39] OF BYTE;
    BigEndian, BeginTrial, NextSection : BOOL;
    Fresh, GasProof, FlowProof, Tracking, EndPass : BOOL;
    Job : UINT;
END_VAR
VAR_OUTPUT
    Phase : UINT;
    Fault : UINT;
    SimReady, SimStart : BOOL;
    SimJob : UINT;
    CurrentTenths : UINT;
    VoltageHundredths : UINT;
END_VAR
VAR
    First, Beat, PrevBeat, Changed, Active, Stable, Idle : BOOL;
    Age, Ticks : UINT;
    SawLow, PrevBegin, Order : BOOL;
END_VAR

Beat := (Rx[0] AND 1) <> 0;
IF NOT First THEN Order := BigEndian; END_IF;
IF First AND (Beat <> PrevBeat) THEN
    Changed := TRUE;
    Age := 0;
ELSIF Age < 1000 THEN
    Age := Age + 1;
END_IF;
First := TRUE;
PrevBeat := Beat;
IF BigEndian THEN
    CurrentTenths := BYTE_TO_UINT(Rx[10]) * 256 + BYTE_TO_UINT(Rx[11]);
    VoltageHundredths := BYTE_TO_UINT(Rx[8]) * 256 + BYTE_TO_UINT(Rx[9]);
ELSE
    CurrentTenths := BYTE_TO_UINT(Rx[11]) * 256 + BYTE_TO_UINT(Rx[10]);
    VoltageHundredths := BYTE_TO_UINT(Rx[9]) * 256 + BYTE_TO_UINT(Rx[8]);
END_IF;
Active := (Rx[0] AND 16#78) <> 0;
Idle := NOT Active AND (CurrentTenths = 0);
Stable := ((Rx[0] AND 16#78) = 16#78) AND ((Rx[1] AND 2) <> 0)
          AND (CurrentTenths > 0) AND (VoltageHundredths > 0);
IF Ticks < 60000 THEN Ticks := Ticks + 1; END_IF;
IF Fault = 0 THEN
    IF Order <> BigEndian THEN Fault := 14;
    ELSIF NOT Fresh OR (Age > 75) THEN Fault := 1;
    ELSIF NOT GasProof OR NOT FlowProof THEN Fault := 2;
    ELSIF NOT Tracking THEN Fault := 3;
    ELSIF (Job = 0) OR (Job > 1000) OR ((Phase > 0) AND (Job <> SimJob)) THEN Fault := 4;
    ELSIF ((Rx[0] AND 16#86) <> 2) OR ((Rx[1] AND 9) <> 1)
        OR ((Rx[2] AND 16#2B) <> 0) OR ((Rx[4] AND 16#C0) <> 0)
        OR ((Rx[4] AND 3) = 3) OR ((Rx[6] AND 31) <> 7)
        OR ((Rx[16] OR Rx[17] OR Rx[18] OR Rx[19]) <> 0) THEN Fault := 5;
    ELSIF NextSection AND ((Phase <> 50) OR BeginTrial OR EndPass OR PrevBegin) THEN Fault := 15;
    ELSIF EndPass AND (Phase < 30) THEN Fault := 6;
    ELSE
        CASE Phase OF
            0: IF NOT Idle THEN Fault := 7;
               ELSIF Changed AND NOT BeginTrial THEN SawLow := TRUE;
               ELSIF SawLow AND BeginTrial AND NOT PrevBegin THEN
                   SimJob := Job; Phase := 10; Ticks := 0;
               END_IF;
           10: IF NOT Idle THEN Fault := 7;
               ELSIF Ticks >= 10 THEN Phase := 20; Ticks := 0; END_IF;
           20: IF Stable THEN Phase := 30; Ticks := 0;
               ELSIF Ticks >= 200 THEN Fault := 8; END_IF;
           30: IF NOT Stable THEN Fault := 9;
               ELSIF EndPass THEN Phase := 40; Ticks := 0;
               ELSIF Ticks >= 6000 THEN Fault := 10; END_IF;
           40: IF Idle THEN Phase := 50; Ticks := 0;
               ELSIF Ticks >= 200 THEN Fault := 11; END_IF;
           50: IF NOT Idle THEN Fault := 12;
               ELSIF NextSection THEN Phase := 55; Ticks := 0; SawLow := FALSE; END_IF;
           (* Simulation only. Preserve job, heartbeat history and fault latch between sections. *)
           55: IF NOT Idle OR EndPass THEN Fault := 12;
               ELSIF NOT BeginTrial THEN SawLow := TRUE;
               ELSIF SawLow AND NOT PrevBegin THEN Phase := 10; Ticks := 0;
               ELSE Fault := 15; END_IF;
        ELSE Fault := 13;
        END_CASE;
    END_IF;
END_IF;
PrevBegin := BeginTrial;
IF Fault <> 0 THEN Phase := 90; END_IF;
SimReady := (Phase >= 10) AND (Phase <= 40);
SimStart := (Phase = 20) OR (Phase = 30);
END_FUNCTION_BLOCK
