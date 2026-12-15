#ifndef REVERSE_FLEET_H
#define REVERSE_FLEET_H

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    FLEET_NORMAL,
    FLEET_CITY,
    FLEET_CORNERIA,
    FLEET_LEON,
    FLEET_FIGHTERS,
    FLEET_TRIPOD,
} FleetPaint;

extern FleetPaint gFleetPaint;
void* Reverse_BaseData(const char* path);

#ifdef __cplusplus
}
#endif
#endif
