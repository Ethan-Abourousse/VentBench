#include "pid.hpp"

#include <gtest/gtest.h>
#include <stdexcept>

TEST(PID, LimitsOutputAndAvoidsWindup) {
    ventbench::PID pid(2.0, 1.0, 0.0, 5.0, 0.0, 10.0);
    for (int i = 0; i < 100; ++i) {
        EXPECT_DOUBLE_EQ(pid.step(20.0, 0.0, 0.1), 10.0);
    }
    EXPECT_DOUBLE_EQ(pid.integral(), 0.0);
    EXPECT_DOUBLE_EQ(pid.step(0.0, 0.0, 0.1), 5.0);
}

TEST(PID, ResetClearsAccumulatedState) {
    ventbench::PID pid(0.0, 1.0, 0.0, 5.0, 0.0, 10.0);
    EXPECT_DOUBLE_EQ(pid.step(1.0, 0.0, 1.0), 6.0);
    pid.reset();
    EXPECT_DOUBLE_EQ(pid.step(0.0, 0.0, 1.0), 5.0);
}

TEST(PID, RejectsInvalidInputs) {
    EXPECT_THROW(ventbench::PID(-1, 0, 0, 0, 0, 1), std::invalid_argument);
    ventbench::PID pid(1, 0, 0, 0, 0, 1);
    EXPECT_THROW(pid.step(1, 0, 0), std::invalid_argument);
}
