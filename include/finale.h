#ifndef FINALE_H
#define FINALE_H
#include <stdbool.h>
typedef struct Player Player;
enum { CORNERIA_PHASE_PIGMA_FINALE = 1 };
bool Finale_IsActive(void);
bool Finale_IsQueued(void);
bool Finale_Completed(void);
bool Finale_HardRoute(void);
void Finale_Reset(void);
void Finale_Queue(void);
void Finale_Start(Player* player);
void Finale_Intro(Player* player);
void Finale_Complete(Player* player);
void Finale_Finish(void);
void Finale_DrawHUD(void);
bool Finale_DrawRadio(void);
#endif
