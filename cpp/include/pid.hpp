#pragma once

namespace ventbench {

class PID {
public:
    PID(double kp, double ki, double kd, double bias, double minimum, double maximum);
    double step(double setpoint, double measurement, double dt);
    void reset();
    double integral() const;

private:
    double kp_, ki_, kd_, bias_, minimum_, maximum_;
    double integral_ = 0.0;
    double previous_error_ = 0.0;
    bool has_previous_ = false;
};

}  // namespace ventbench
