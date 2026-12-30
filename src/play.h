#pragma once
#include "pack.h"
#include "move.h"

enum Kind {
#define THING(name, numbers) T_##name,
#include "things.h"
#undef THING
    T_SHOT_COIN, T_SHOT_BOMB, T_SHOT_FLAME, T_SHOT_STAR, T_SHOT_SHELL,                                                                /* the player's */
    T_FOE_COIN, T_FOE_FIRE, T_FOE_BLUE, T_FOE_MARBLE, T_FOE_SHELL, T_FOE_SPINY, T_FOE_PELLET, T_FOE_BALL, T_FOE_BOMB, T_FOE_FLAMES,   /* theirs */
    T_FX_MIST, T_FX_BOOM, T_FX_SPARK,                                                                                                 /* only to look at */
    T_COUNT
};
#define FOE_KINDS 10

#define PLAYER_RADIUS 48
#define PLAYER_HEIGHT 168
#define PLAYER_EYE 126
#define STEP 74
#define FULL 100

enum { W_FIST, W_CANNON, W_TRIPLE, W_GATLING, W_BOMBS, W_FIRE, W_STAR, W_SHELL, W_RED, W_GRAB, WEAPONS };
enum { POWER_STAR, POWER_VANISH, POWER_WING, POWER_METAL, POWER_LIGHT, POWERS };

struct Mob;

struct Player {
    struct Body body;
    s16 yaw;                     /* 0 east, 0x4000 north */
    s16 health, armor, coins, purse; /* health and armor: 0..200; purse: most coins */
    u8 keys;                     /* 1 blue, 2 red, 4 yellow */
    u8 weapon, nextWeapon, map;  /* map: 1 the sign is found, 2 the map is open */
    u16 owned;                   /* a bit for each weapon */
    s16 cool, swap, shotTime;    /* frames until the next shot, position of the weapon change, frames since the last shot */
    s16 power[POWERS];           /* frames left */
    s16 dead, hurt, flash;       /* frames */
    f32 eye, bob, sway, shake, spin;
    u32 bobPhase;
    s16 stepTime;
    s16 hurtFrom, hurtTime;      /* direction of the last hit, frames that it still shows */
    s16 ending;                  /* frames on the floor that ends the first world */
    s16 burn;                    /* frames over a floor that hurts, less for every two frames away from it */
    u8 before;                   /* the weapon that ran out of coins, 0: none */
    u8 wait;                     /* it came back by itself and fires only with a new press */
    struct Mob *rival;           /* the last big foe that he hit */
    s16 rivalTime;               /* frames that its health still shows */
    struct Mob *held;            /* whom he carries in the gloves, NULL: nobody */
};
extern struct Player player;

enum { G_TITLE, G_PLAY, G_TALLY, G_END };
#define PASSWORD 8 /* letters */
struct Game {
    s32 state, number, skill;    /* number: of the level in the pack; skill: 0 easy, 1 normal, 2 hard */
    u32 time, stateTime;         /* frames */
    s32 lives, foes, secrets, items, foesDone, secretsDone, itemsDone;
    s32 exit, paused, menu, leave; /* exit: 0 no, 1 yes, 2 secret; leave: frames until the level script starts again */
    s32 keep;                    /* the next level starts with what the player has now, KEEP_RETRY: with what he had when this one began, after a lost life */
    s32 typing;                  /* on the title: the letter of the password that is chosen, from 1 on, 0: none */
    u8 typed[PASSWORD];          /* numbers of the letters */
};
extern struct Game game;
#define KEEP_RETRY 2

struct Kinds {
    u8 geo, topGeo;              /* models, numbers of geos[] in cast.c */
    u8 state, opacity;           /* fixed picture, 255: solid */
    u8 attack, shot, damage, windup;
    s8 stand, walk, shoot, hurt, die;
    u16 look, topLook;
    s16 lift, topLift;           /* how far the origin of the model is above the feet */
    s16 radius, height, health, range;
    f32 scale, tall, topScale, speed;
    void *anims;
    s32 wake, fire, pain, death; /* sounds */
    u8 weight;                   /* counts as so many foes when there are too many to draw, 0 and 1: a usual one */
};
extern const struct Kinds *kinds[T_COUNT];
enum { LOOK_BILLBOARD = 1, LOOK_SPIN = 2, LOOK_CYCLE = 4, LOOK_FLY = 8, LOOK_SOLID = 16, LOOK_HIDE = 32, LOOK_HOVER = 64, LOOK_SNUFIT = 128, LOOK_IRIS = 256 };
enum { ATT_NONE, ATT_TOUCH, ATT_SHOT, ATT_RUSH, ATT_THREE, ATT_FAN };

struct Part { Gfx *list; f32 scale, at[3]; s16 turn[3], layer; };
extern const struct Part weaponParts[];
extern const u8 weaponFirst[];

enum { M_FREE, M_ITEM, M_SCENE, M_SLEEP, M_CHASE, M_AIM, M_HURT, M_DYING, M_SHOT, M_FX, M_HELD, M_THROWN };
struct Mob {
    struct Body body;
    struct Object *obj, *top;
    const struct Kinds *k;
    struct Mob *foe;             /* whom it is after, NULL: the player */
    f32 scale, squash;
    s16 yaw, wish, health, anim;
    s16 time, cool, detour, age, hidden, pitch;
    u8 kind, state, friendly, stage, ambush, animTime, volley;
    s8 side;
    u8 recent;                   /* frames since it aimed: such a foe is always drawn */
};
#define MOBS 1200
extern struct Mob mobs[MOBS];
extern s32 mobsUsed;
extern s32 nEaten;             /* so many mushrooms of this level gave their life */

/* cast.c */
void cast_load(u32 set);
/* player.c */
void player_new_game(void);
void player_fresh(struct Player *p, s32 number); /* what he begins this level with when he brings nothing */
extern struct Player playerEntry;               /* what he came into this level with */
void player_start(void);
void player_update(void);
void player_hurt(s32 damage, f32 x, f32 y);
void view_update(void);
/* weapon.c */
void weapon_update(void);
void weapon_give(u32 w);
void weapon_again(void);       /* back to the weapon that ran out, once there are coins for it */
s32 weapon_best(void);         /* the best one that he has and can pay */
s32 weapon_cost(u32 w);
Gfx *weapon_draw(u32 layer);
/* mobs.c */
void mobs_start(void);
void mobs_update(void);
void mobs_show(void);
struct Mob *mob_new(u32 kind, f32 x, f32 y, f32 z, u32 state);
void mob_hurt(struct Mob *m, s32 damage, struct Mob *by, f32 x, f32 y);
struct Mob *shoot(u32 kind, struct Mob *by, f32 x, f32 y, f32 z, f32 vx, f32 vy, f32 vz, s32 damage);
s32 grab(s32 bombs);           /* the gloves: throws what he carries, or takes hold of what is in front of him, also Bob-ombs? -> 0 nothing there, -1 too heavy */
struct Mob *aim_at(f32 *dx, f32 *dy, f32 *dz, f32 reach); /* the foe that the player looks at */
void boom(f32 x, f32 y, f32 z, f32 radius, s32 damage, struct Mob *by);
void puff(f32 x, f32 y, f32 z, f32 scale);
void noise(void);
s32 squeeze(struct Sector *s, s32 crush);
s32 teleport(u32 tag, struct Mob *mob);
/* world.c */
void world_start(void);
void world_update(void);
s32 trigger(struct Line *l, u32 how, struct Mob *mob, f32 side);
void cross_lines(struct Body *b, f32 x, f32 y, struct Mob *mob);
void shoot_lines(f32 x, f32 y, f32 dx, f32 dy, struct Mob *mob);
void use_line(f32 x, f32 y, f32 fx, f32 fy, struct Mob *mob);
void boss_dead(u32 tag, s32 door);
/* script.c */
void level_exit(s32 secret);
s32 next_level(s32 secret);    /* number of the level after this one, -1: none */
s32 find_level(u32 episode, u32 map);
s32 level_waits(void);         /* the chosen world is still on its way through the controller port: percent, else -1 */
void game_boss(u32 kind);
/* password.c */
void password_make(u8 *letters, struct Player *p, s32 number, s32 lives);
s32 password_take(const u8 *letters); /* -> the level, or -1 if it is none, -2 to -5 if its world is in episode 1 to 4 and those are not here. Fills the player, the lives and the difficulty */
extern const char passwordLetters[];
/* fx.c */
void sound_at(s32 sound, f32 x, f32 y, f32 z);
void sound_here(s32 sound);
void message(const char *text);
extern s32 messageTime;
void overlay(void);
