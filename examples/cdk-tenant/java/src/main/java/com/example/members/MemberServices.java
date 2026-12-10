/*
 * Copyright 2026 Autessa, Inc.
 * SPDX-License-Identifier: Apache-2.0
 */

package com.example.members;

import com.autessa.cdk.Agent;
import com.autessa.cdk.AutessaProject;
import com.autessa.cdk.ColumnType;
import com.autessa.cdk.FirewallPolicy;
import com.autessa.cdk.Grant;
import com.autessa.cdk.Project;
import com.autessa.cdk.Role;
import com.autessa.cdk.Table;
import com.autessa.cdk.Tool;
import com.autessa.cdk.Variable;
import java.util.List;
import java.util.Map;

/**
 * A member-services tenant, with the Autessa CDK: two tables, a shared AutessaScript type, a tool, an
 * agent with a phone line, a React app, and who may use what. The same project deploys to dev and prod (see autessa.stages.yaml).
 *
 * <pre>
 * mvn autessa-cdk:build
 * mvn autessa-cdk:diff   -Dautessa.stage=dev
 * mvn autessa-cdk:deploy -Dautessa.stage=dev
 * </pre>
 */
public class MemberServices implements AutessaProject {

  @Override
  public Project define() {
    Project p = Project.create("member-services").description("Member cases, a helper agent and a portal");

    Variable model = p.variable("model").defaultValue("small");
    Variable greeting = p.variable("greeting").defaultValue("Hi! How can I help with your account?");

    // Tables.
    Table members =
        p.table("members")
            .name("Members")
            .column("memberId", ColumnType.SHORT_TEXT, c -> c.nullable(false).indexed())
            .column("fullName", ColumnType.SHORT_TEXT)
            .column("email", ColumnType.SHORT_TEXT)
            .select("tier", "STANDARD", "PREMIER");

    Table cases =
        p.table("cases")
            .name("MemberCases")
            .column("memberId", ColumnType.SHORT_TEXT, c -> c.nullable(false).indexed())
            .column("summary", ColumnType.LONG_TEXT)
            .column("assignee", ColumnType.SHORT_TEXT)
            .select("status", "OPEN", "CLOSED")
            .vectorize("summary")
            .knowledgeBase(true);

    // A secret by name only; the value lives in Autessa Secrets in each tenant, never in code.
    p.secret("crm-token", "member-crm-token").description("Lets open-case file the case in the CRM");

    // A shared AutessaScript type, kept in the company's script library.
    p.type("member-tier").name("MemberTier").description("Member-tier rules shared by case tools").source("types/member_tier.as");

    // An AutessaScript tool.
    Tool openCase =
        p.tool("open-case")
            .description("Opens a case for a member and returns its status")
            .source("tools/open_case.as")
            .inputSchema("""
                {"type":"object","properties":{"memberId":{"type":"string"},"summary":{"type":"string"}},
                 "required":["memberId","summary"]}""");

    FirewallPolicy policy = p.firewallPolicy("member-policy").set("mode", "ENFORCE");

    // The agent.
    Agent helper =
        p.agent("member-helper")
            .instructions("You help members with their accounts. Open a case when you can't solve it. Never read back card numbers.")
            .model(model.ref())
            .greeting(greeting.ref())
            .tools(openCase)
            .knowledge(cases)
            .firewallPolicy(policy);

    // A phone line for the agent. No company number has area code 425 yet, so deploy would buy one:
    // the diff marks it WILL PURCHASE, and deploy needs -Dautessa.allowPurchase=true and a stage
    // with allowPhonePurchase: true (only dev).
    p.phoneNumber("member-line").country("US").areaCode("425").routeTo(helper).greeting(greeting.ref());

    // The React app (no build step: apps/member-portal is served as is).
    p.app("member-portal").name("Member portal").dir("apps/member-portal").entry("index.html").agents(helper);

    // Who may use what.
    Role staff = p.role("support-staff").name("Support staff").permissions("CASES_READ");
    p.grant("staff-use-helper").companyRole("Developer").on(helper).level(Grant.Level.USE);
    p.grant("staff-view-cases").companyRole("Developer").on(cases).level(Grant.Level.VIEW);
    p.grant("leads-edit-members").companyRole("Manager").on(members).level(Grant.Level.EDIT);
    cases.rowLevelSecurity("own-cases", List.of(Table.Operation.READ),
        Map.of("column", "assignee", "equals", "{{user.email}}"), staff);
    p.apiKeyScope("portal-key").name("Member portal").allow(helper, "USE");
    return p;
  }
}
