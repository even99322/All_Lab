import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Alert,
  Badge,
  Breadcrumb,
  Button,
  Card,
  Checkbox,
  Container,
  Dialog,
  Divider,
  DropdownMenu,
  EmptyState,
  ErrorState,
  FormField,
  Grid,
  IconButton,
  Input,
  LoadingSpinner,
  NavigationItem,
  Pagination,
  Radio,
  Select,
  Skeleton,
  Stack,
  Switch,
  Table,
  Tabs,
  Textarea,
  Toast,
  Tooltip,
  Typography,
} from "../../components";
import { GlobalControls } from "../../layouts/GlobalControls";
import { useTheme } from "../../theme/useTheme";
import { useI18n } from "../../i18n/useI18n";
import { routePaths } from "../../routes/routeDefinitions";

export function ComponentGalleryPage() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [toastVisible, setToastVisible] = useState(false);
  const [activeTab, setActiveTab] = useState("overview");
  const [page, setPage] = useState(2);
  const { mode, resolvedAppearance } = useTheme();
  const { t } = useI18n();
  const appearanceLabels = {
    light: t("common.appearanceLight"),
    dark: t("common.appearanceDark"),
    system: t("common.appearanceSystem"),
  };
  const sampleRows = [
    {
      module: t("public.page.home.title"),
      availability: t("common.developmentFoundation"),
    },
    { module: t("workspace.title"), availability: t("common.previewOnly") },
  ];
  const swatches = [
    [t("gallery.swatchBackground"), "--color-bg"],
    [t("gallery.swatchSurface"), "--color-surface"],
    [t("gallery.swatchPrimaryText"), "--color-text-primary"],
    [t("gallery.swatchSecondaryText"), "--color-text-secondary"],
    [t("gallery.swatchBorder"), "--color-border"],
    [t("gallery.swatchAccent"), "--color-accent"],
    [t("gallery.swatchSuccess"), "--color-success"],
    [t("gallery.swatchWarning"), "--color-warning"],
    [t("gallery.swatchError"), "--color-error"],
    [t("gallery.swatchInfo"), "--color-info"],
  ];
  const tabs = [
    {
      id: "overview",
      label: t("gallery.overview"),
      content: t("gallery.tabOverviewContent"),
    },
    {
      id: "details",
      label: t("gallery.details"),
      content: t("gallery.tabDetailsContent"),
    },
  ];

  return (
    <main className="component-gallery">
      <header className="component-gallery__header">
        <div>
          <p className="eyebrow">{t("gallery.localOnly")}</p>
          <h1>{t("gallery.title")}</h1>
          <p>{t("gallery.description")}</p>
        </div>
        <Stack align="end" gap={2}>
          <Badge variant="info">{t("gallery.version")}</Badge>
          <Typography as="p" variant="caption">
            {t("gallery.selectedMode", {
              mode: appearanceLabels[mode],
              appearance: appearanceLabels[resolvedAppearance],
            })}
          </Typography>
          <GlobalControls />
        </Stack>
      </header>

      <section
        className="component-gallery__section"
        aria-labelledby="tokens-heading"
      >
        <h2 id="tokens-heading">{t("gallery.tokensHeading")}</h2>
        <Grid columns={4} minColumnWidth="small" gap={3}>
          {swatches.map(([name, token]) => (
            <Card key={token} padding="compact">
              <Stack direction="row" align="center" gap={3}>
                <span
                  aria-hidden="true"
                  className="gallery-swatch"
                  style={{ background: `var(${token})` }}
                />
                <Stack gap={1}>
                  <Typography as="span" variant="label">
                    {name}
                  </Typography>
                  <Typography as="code" variant="caption">
                    {token}
                  </Typography>
                </Stack>
              </Stack>
            </Card>
          ))}
        </Grid>
        <Stack gap={3}>
          <Typography as="span" variant="display">
            {t("gallery.displayScale")}
          </Typography>
          <Typography as="h2" variant="h2">
            {t("gallery.typographyExample")}
          </Typography>
          <Typography as="h3" variant="h3">
            {t("gallery.sectionHeading")}
          </Typography>
          <Typography as="p" variant="body">
            {t("gallery.bodyExample")}
          </Typography>
          <Typography as="code" variant="code">
            {t("gallery.codeExample")}
          </Typography>
        </Stack>
      </section>

      <section
        className="component-gallery__section"
        aria-labelledby="actions-heading"
      >
        <h2 id="actions-heading">{t("gallery.actionsHeading")}</h2>
        <div className="gallery-row">
          <Button>{t("gallery.primaryAction")}</Button>
          <Button variant="secondary">{t("gallery.secondaryAction")}</Button>
          <Button variant="outline">{t("gallery.outlineAction")}</Button>
          <Button variant="ghost">{t("gallery.ghostAction")}</Button>
          <Button variant="danger">{t("gallery.destructiveAction")}</Button>
          <Button disabled>{t("gallery.disabled")}</Button>
          <Button loading>{t("gallery.loading")}</Button>
          <IconButton aria-label={t("gallery.addItem")}>＋</IconButton>
          <Tooltip content={t("gallery.tooltipHint")}>
            <Button variant="outline">{t("gallery.focusForTooltip")}</Button>
          </Tooltip>
        </div>
        <div className="gallery-row">
          <Badge>{t("gallery.neutral")}</Badge>
          <Badge variant="success">{t("gallery.success")}</Badge>
          <Badge variant="warning">{t("gallery.warning")}</Badge>
          <Badge variant="error">{t("gallery.error")}</Badge>
          <Badge variant="info">{t("gallery.swatchInfo")}</Badge>
          <Divider orientation="vertical" />
          <Button onClick={() => setDialogOpen(true)} variant="outline">
            {t("gallery.openDialog")}
          </Button>
          <Button onClick={() => setToastVisible(true)} variant="outline">
            {t("gallery.showToast")}
          </Button>
        </div>
        <Alert title={t("gallery.systemNotice")} variant="info">
          {t("gallery.statusColors")}
        </Alert>
      </section>

      <section
        className="component-gallery__section"
        aria-labelledby="forms-heading"
      >
        <h2 id="forms-heading">{t("gallery.formsHeading")}</h2>
        <Grid columns={2} minColumnWidth="medium" gap={5}>
          <FormField
            id="gallery-email"
            label={t("gallery.email")}
            hint={t("gallery.emailHint")}
            required
          >
            <Input
              autoComplete="email"
              id="gallery-email"
              placeholder={t("gallery.emailPlaceholder")}
              type="email"
            />
          </FormField>
          <FormField id="gallery-message" label={t("gallery.message")}>
            <Textarea
              id="gallery-message"
              placeholder={t("gallery.messagePlaceholder")}
              rows={3}
            />
          </FormField>
          <FormField id="gallery-select" label={t("gallery.selectRole")}>
            <Select defaultValue="viewer" id="gallery-select">
              <option value="viewer">{t("gallery.viewer")}</option>
              <option value="editor">{t("gallery.editor")}</option>
            </Select>
          </FormField>
          <Stack gap={3}>
            <Checkbox defaultChecked>{t("gallery.receiveUpdates")}</Checkbox>
            <Checkbox disabled>{t("gallery.disabledCheckbox")}</Checkbox>
            <Radio defaultChecked name="gallery-radio" value="one">
              {t("gallery.optionOne")}
            </Radio>
            <Radio name="gallery-radio" value="two">
              {t("gallery.optionTwo")}
            </Radio>
            <Switch defaultChecked>{t("gallery.enablePreview")}</Switch>
            <Switch disabled>{t("gallery.disabledSwitch")}</Switch>
          </Stack>
        </Grid>
      </section>

      <section
        className="component-gallery__section"
        aria-labelledby="navigation-heading"
      >
        <h2 id="navigation-heading">{t("gallery.navigationHeading")}</h2>
        <Stack gap={4}>
          <Breadcrumb
            items={[
              { label: t("gallery.home"), href: routePaths.home },
              {
                label: t("gallery.components"),
                href: routePaths.componentGallery,
              },
              { label: t("gallery.navigation") },
            ]}
            label={t("gallery.breadcrumb")}
            renderLink={(href, children) => <Link to={href}>{children}</Link>}
          />
          <Stack direction="row" align="center" gap={3} wrap>
            <NavigationItem to={routePaths.home}>
              {t("gallery.homeRoute")}
            </NavigationItem>
            <DropdownMenu
              label={t("gallery.actions")}
              items={[
                {
                  label: t("gallery.firstAction"),
                  onSelect: () => setToastVisible(true),
                },
                {
                  label: t("gallery.unavailableAction"),
                  disabled: true,
                  onSelect: () => undefined,
                },
                {
                  label: t("gallery.anotherAction"),
                  onSelect: () => setToastVisible(true),
                },
              ]}
            />
            <Tabs
              items={tabs}
              label={t("gallery.galleryTabs")}
              onChange={setActiveTab}
              value={activeTab}
            />
          </Stack>
        </Stack>
      </section>

      <section
        className="component-gallery__section"
        aria-labelledby="feedback-heading"
      >
        <h2 id="feedback-heading">{t("gallery.feedbackHeading")}</h2>
        <Grid columns={2} minColumnWidth="medium" gap={4}>
          <Alert title={t("gallery.systemsReady")} variant="success">
            {t("gallery.positiveFeedback")}
          </Alert>
          <Alert title={t("gallery.reviewNeeded")} variant="warning">
            {t("gallery.warningDescription")}
          </Alert>
          <Alert title={t("gallery.somethingWentWrong")} variant="error">
            {t("gallery.errorDescription")}
          </Alert>
          <Card padding="compact">
            <Stack direction="row" align="center" gap={3}>
              <LoadingSpinner label={t("gallery.loadingRecords")} />
              <span>{t("gallery.loadingPreview")}</span>
            </Stack>
            <div className="gallery-skeletons">
              <Skeleton height="0.75rem" width="82%" />
              <Skeleton height="0.75rem" width="54%" />
              <Skeleton height="2.5rem" rounded width="2.5rem" />
            </div>
          </Card>
          <EmptyState
            description={t("gallery.emptyDescription")}
            title={t("gallery.noRecords")}
          />
          <ErrorState
            description={t("gallery.retryDescription")}
            onRetry={() => setToastVisible(true)}
            title={t("gallery.requestFailed")}
          />
        </Grid>
      </section>

      <section
        className="component-gallery__section"
        aria-labelledby="data-heading"
      >
        <h2 id="data-heading">{t("gallery.dataHeading")}</h2>
        <Card padding="compact">
          <Table
            caption={t("gallery.exampleAvailability")}
            columns={[
              { key: "module", header: t("gallery.module") },
              { key: "availability", header: t("gallery.availability") },
            ]}
            rowKey={(row) => row.module}
            rows={sampleRows}
          />
        </Card>
        <Pagination
          label={t("gallery.resultPages")}
          onPageChange={setPage}
          page={page}
          pageCount={8}
        />
        <Container size="narrow">
          <Card padding="compact">
            <Stack gap={2}>
              <strong>{t("gallery.stackContainer")}</strong>
              <span>{t("gallery.layoutTokenDescription")}</span>
            </Stack>
          </Card>
        </Container>
        <Grid columns={3} gap={3}>
          <Card padding="compact">{t("gallery.gridCellOne")}</Card>
          <Card padding="compact">{t("gallery.gridCellTwo")}</Card>
          <Card padding="compact">{t("gallery.gridCellThree")}</Card>
        </Grid>
      </section>

      <Dialog
        footer={
          <Button onClick={() => setDialogOpen(false)}>
            {t("gallery.dialogDone")}
          </Button>
        }
        onClose={() => setDialogOpen(false)}
        open={dialogOpen}
        title={t("gallery.dialogTitle")}
      >
        <p>{t("gallery.dialogDescription")}</p>
      </Dialog>
      {toastVisible && (
        <div className="gallery-toast">
          <Toast
            description={t("gallery.toastDescription")}
            onDismiss={() => setToastVisible(false)}
            title={t("gallery.toastTitle")}
            variant="success"
          />
        </div>
      )}
    </main>
  );
}
