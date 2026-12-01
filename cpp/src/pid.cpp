#include "pid.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace ventbench {

PID::PID(double kp, double ki, double kd, double bias, double minimum, double maximum)
    : kp_(kp), ki_(ki), kd_(kd), bias_(bias), minimum_(minimum), maximum_(maximum) {
    if (!std::isfinite(kp) || !std::isfinite(ki) || !std::isfinite(kd) ||
        !std::isfinite(bias) || !std::isfinite(minimum) || !std::isfinite(maximum) ||
        kp < 0 || ki < 0 || kd < 0 || minimum >= maximum || bias < minimum ||
        bias > maximum) {
        throw std::invalid_argument("invalid PID parameters");
    }
}

double PID::step(double setpoint, double measurement, double dt) {
    if (!std::isfinite(setpoint) || !std::isfinite(measurement) ||
        !std::isfinite(dt) || dt <= 0) {
        throw std::invalid_argument("invalid PID input");
    }
    const double error = setpoint - measurement;
    const double derivative = has_previous_ ? (error - previous_error_) / dt : 0.0;
    const double candidate = integral_ + error * dt;
    const double raw = bias_ + kp_ * error + ki_ * candidate + kd_ * derivative;
    if (!std::isfinite(error) || !std::isfinite(derivative) ||
        !std::isfinite(candidate) || !std::isfinite(raw)) {
        throw std::overflow_error("PID arithmetic overflow");
    }
    if ((raw <= maximum_ && raw >= minimum_) ||
        (raw > maximum_ && error < 0) || (raw < minimum_ && error > 0)) {
        integral_ = candidate;
    }
    previous_error_ = error;
    has_previous_ = true;
    return std::clamp(raw, minimum_, maximum_);
}

void PID::reset() {
    integral_ = 0.0;
    previous_error_ = 0.0;
    has_previous_ = false;
}

double PID::integral() const { return integral_; }

}  // namespace ventbench
