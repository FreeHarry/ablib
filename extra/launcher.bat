:: ============================================================================
:: APPLICATION LAUNCHER
:: Be careful to change lines inside this block. They are used to update the
:: launcher by itself.
::
:: Author and Copyright © 2011-2024 Harald Hanöfner
:: MIT License

:: Initialization start of the launcher
:initentry

@echo off
chcp 65001 >nul
setlocal
title Launch {$APP_NAME}

:: Each change of the launcher will trigger updating the client application
set lastUpdate=0000-00-00 00:00
set /a updated+= 0

:: Define client and server directories
set launcher=%~nx0
set clientDir=%~dp0.
set serverDir={$SERVER_DIR}

:: Check possible problems
set emsg=Client and Server path are identical!
if "%clientDir%" EQU "%serverDir%" (msg * %emsg% & goto :eof)
set emsg=Server path "%serverDir%" in launcher "%~0" doesn't exist!
if not exist "%serverDir%" (msg * %emsg% & goto launchentry)

:: Synchronize the launcher
:: If the launcher was updated by itself go back to :initentry
(
robocopy "%serverDir%" "%clientDir%" "%launcher%" >NUL
if ERRORLEVEL 1 (set /a updated+= 1 & goto initentry) else (goto launchentry)
)
:launchentry

:: ============================================================================
:: All code below will run AFTER updating the launcher.
