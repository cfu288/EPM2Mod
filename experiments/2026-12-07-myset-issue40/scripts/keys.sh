# keys.sh: key sequences of the boot lab for this build (sourced by the scenario scripts; research code).
# Without a card. The lab's keys: CUSTOM2 is Fn, CUSTOM1 the record button.
CM="MENU RIGHT OK DOWN DOWN DOWN RIGHT"                      # MENU, SETUP, Custom Menu: the list of groups at A
BF="$CM DOWN RIGHT RIGHT"                                    # B. Button/Dial, Button Function: the rows at Fn Function
ROWON="$BF DOWN DOWN DOWN DOWN DOWN DOWN RIGHT DOWN OK MENU MENU MENU"   # Mysets for iAUTO: Off -> On (wraps)
ROWOFF="$ROWON"                                              # the same keys: On -> Off
FN1="$BF RIGHT UP UP UP UP UP UP UP OK MENU MENU MENU"  # Fn Function: Live Guide -> Myset1 (as the earlier sheets)
SAVE="MENU RIGHT OK RIGHT OK"                                # Reset/Myset (no card: the first row of Shooting Menu 1)
save() { local d=""; for i in $(seq 1 "$1"); do d="$d DOWN"; done; echo "$SAVE$d RIGHT OK MENU MENU"; }   # Myset n, Set
recall() { local d=""; for i in $(seq 1 "$1"); do d="$d DOWN"; done; echo "$SAVE$d OK UP OK MENU"; }     # Myset n, Yes
EV07="UP RIGHT RIGHT OK"                                     # exposure compensation +0.7 (from 0.0)
EV0="UP LEFT LEFT OK"                                        # -0.7 (from +0.7 back to 0.0)
IAUTO="MENU RIGHT RIGHT RIGHT"                               # the mode screen, then the iAUTO position (from P/A/S/M)
