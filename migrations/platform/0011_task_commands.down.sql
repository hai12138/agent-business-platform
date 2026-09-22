-- Only part of the atomic disposable Runtime down bundle; operational rollback retains facts.
DROP TABLE IF EXISTS platform_runtime.task_commands RESTRICT;
DROP TRIGGER IF EXISTS command_guard ON platform_runtime.commands;
DROP TRIGGER IF EXISTS command_truncate_guard ON platform_runtime.commands;
DROP FUNCTION IF EXISTS platform_runtime.guard_command() RESTRICT;
