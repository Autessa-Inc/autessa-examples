/*
 * Copyright 2026 Autessa, Inc.
 * SPDX-License-Identifier: Apache-2.0
 */
package com.example.repairdesk;

import com.autessa.cdk.AutessaProject;
import com.autessa.cdk.Project;
import com.autessa.cdk.Tool;
import java.util.Map;

/**
 * A bike shop's repair desk agent, in code: one agent, the tool it calls, and its firewall.
 *
 * <pre>
 * mvn autessa-cdk:test                              run tests/ offline (the model is stubbed)
 * mvn autessa-cdk:chat   -Dautessa.agent=RepairDesk talk to it here, on Autessa's models
 * mvn autessa-cdk:diff   -Dautessa.stage=dev        see what a deploy would change
 * mvn autessa-cdk:deploy -Dautessa.stage=dev
 * </pre>
 */
public class RepairDesk implements AutessaProject {

  @Override
  public Project define() {
    Project p = Project.create("repair-desk").description("A bike shop's repair desk agent");

    Tool lookupRepair =
        p.tool("LookupRepair")
            .description("Look up a bike repair ticket by its id. Returns its status, the bike and the day it is ready.")
            .source("tools/lookup-repair.as")
            .inputSchema(
                "{\"type\":\"object\",\"properties\":{\"ticketId\":{\"type\":\"string\","
                    + "\"description\":\"The repair ticket id, for example R1001\"}},\"required\":[\"ticketId\"]}");

    p.agent("RepairDesk")
        .instructions(
            "You answer questions about bike repairs. Look the ticket up before you answer, keep replies to"
                + " one or two sentences, and never read out payment details.")
        .model("small")
        .tools(lookupRepair)
        // The agent's own firewall config: stop prompt injection, and stop the step when a check can't run.
        .firewall(Map.of("ifACheckCantRun", "BLOCK", "userInputs", Map.of("promptInjection", "BLOCK")));
    return p;
  }
}
