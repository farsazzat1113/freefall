cmake_minimum_required(VERSION 3.20)

# Freefall for Windows, native: the floating icon as one .exe, no Python and
# nothing to install beside it. This is the first piece of the Windows shell
# written in C++; the rest of the shell follows it.
project(freefall_native LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT WIN32)
  message(FATAL_ERROR "the native Freefall is a Windows program")
endif()

add_executable(freefall-orb WIN32 src/main.cpp)
target_link_libraries(freefall-orb PRIVATE user32 gdi32)

# A console copy of the same program, so a build (and a person) can read what it
# prints: "on screen at 464,18 (96px), state listening".
add_executable(freefall-orb-console src/main.cpp)
target_link_libraries(freefall-orb-console PRIVATE user32 gdi32)

if(MSVC)
  target_compile_options(freefall-orb PRIVATE /W4 /permissive- /utf-8)
  target_compile_options(freefall-orb-console PRIVATE /W4 /permissive- /utf-8)
  # wmain with the window subsystem: the default entry for /SUBSYSTEM:WINDOWS
  # is wWinMainCRTStartup, which would look for wWinMain and fail to link.
  set_target_properties(freefall-orb PROPERTIES LINK_FLAGS "/SUBSYSTEM:WINDOWS /ENTRY:wmainCRTStartup")
endif()

install(TARGETS freefall-orb RUNTIME DESTINATION bin)
