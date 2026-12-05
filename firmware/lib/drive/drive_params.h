// This rover's drive constants. TODO(team): measure on the real rover (placeholders, untuned).
#pragma once

#include "aapi_ids.h"
#include "mixer.h"

namespace aapi {

constexpr DriveParams ROVER_DRIVE{
    /*track_cm=*/20.0f,         // TODO(team): measure wheel centre to wheel centre
    /*full_speed_cm_s=*/100.0f, // TODO(team): wheel speed at full PWM (on the ground)
    /*min_duty=*/80,            // TODO(team): lowest duty that still turns the wheels
    /*max_speed_cm_s=*/static_cast<float>(MAX_SPEED_CM_S),
};

}  // namespace aapi
